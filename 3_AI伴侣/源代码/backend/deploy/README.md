# 部署手册 · VMware + Nginx + Django + Celery + Redis + MySQL

> 适用版本：本项目第一阶段（后端 Django 5.1 + 前端原生 TS）
> 目标形态：**一台 Linux 虚拟机，80 端口单一入口**，Nginx 既托管前端页面，又把 `/api/` 转给 Django。

---

## 1. 页面清单与接口调用关系

### 1.1 页面清单

前端是单页应用（hash 路由），三个页面：

| # | 页面 | 路由 | 主要内容 | 进入条件 |
|---|---|---|---|---|
| 1 | 注册 / 登录 | `#/auth` | 分段切换登录/注册、密码可见性、前端预校验、女友口吻错误条 | 未登录 |
| 2 | 创建女友 | `#/create` | 三步：选性格（4 选 1）→ 起名（1–20 字）→ 上传头像（jpg/png ≤2MB） | 已登录但无女友 |
| 3 | 聊天 | `#/chat` | 消息列表、时间分组、"对方正在输入"、发送排队、错误气泡 | 已登录且有女友 |

路由守卫：任何直接访问（如手输 `#/chat`）都会按登录态纠正到合法页面，不存在空页面。
`身份未登录 → auth`，`已登录无女友 → create`，`已登录有女友 → chat`。

### 1.2 接口调用关系

页面 → 接口的完整对应（也是 Nginx 需要转发的全部路径，均在 `/api/` 前缀下）：

| 页面 | 触发时机 | 方法 | 路径 | 用途与后续动作 |
|---|---|---|---|---|
| 全局（启动） | 页面加载 | GET | `/api/auth/session/` | 探测登录态；匿名也返回 200，避免控制台 401 |
| 1 注册/登录 | 点「注册」 | POST | `/api/auth/register/` | 成功即登录（下发 Session Cookie）→ 有女友跳聊天，否则跳创建 |
| 1 注册/登录 | 点「登录」 | POST | `/api/auth/login/` | 同上 |
| 1 注册/登录 | 顶栏「退出」 | POST | `/api/auth/logout/` | 清会话 → 回 auth |
| 2 创建女友 | 进入页面 | GET | `/api/partner/` | 已有女友则直接进聊天（避免重复创建） |
| 2 创建女友 | 第三步提交 | POST | `/api/partner/` | multipart：`name` / `personality` / `avatar`；成功 → 跳聊天 |
| 2 创建女友 | 换头像（已有女友） | POST | `/api/partner/avatar/` | 仅换头像 |
| 3 聊天 | 进入页面 | GET | `/api/chat/sessions/` | 取最近会话（没有则等第一条消息自动建会话） |
| 3 聊天 | 进入页面 | GET | `/api/chat/sessions/{id}/messages/` | 恢复历史（首次取最近 50 条） |
| 3 聊天 | 发消息 | POST | `/api/chat/messages/` | 立即 **202** + `task_id` + `session_id`，**不阻塞** |
| 3 聊天 | 气泡下方「正在输入」 | GET | `/api/chat/messages/task/{task_id}/` | 轮询 `pending→generating→done/failed`；`failed` 带 `error_copy` 女友口吻 |
| 3 聊天 | 打开页面后渲染头像 | GET | `/media/avatars/...` | 静态文件，Nginx 直出，不经 Django |
| 3 聊天 | 滑动加载更多 | GET | `/api/chat/sessions/{id}/messages/?after_id=` | 增量拉取 |

对话链路时序（这是"AI 不阻塞接口"的关键）：

```
浏览器                Nginx                Django                 Celery worker        MySQL/Redis
  │  POST /api/chat/messages/  │                     │                    │                 │
  ├──────────────►│──proxy──►│ 存 Message ─────────┼───────────────────►│                 │
  │                            │ 投递任务（Redis broker）│                   │                 │
  │◄── 202 {task_id} ──────────┤                    │                    │                 │
  │                            │                     │                    │◄── 取任务 ───────┤
  │  GET .../task/{id}/ (轮询)  │                     │                    │ 读短期/长期记忆  │
  ├──────────────►│──proxy──►│ 查任务状态（Redis） │                    │ 调 LLM ──────────┤
  │◄── pending/generating ─────┤                    │                    │ 存回复 ──────────┤
  │                            │                     │                    │                 │
  │◄── done {message} ─────────┤                    │◄───────────────────┤                 │
```

> 也就是说：**用户发消息的那一次请求永远不会等 LLM**。Nginx 的 `proxy_read_timeout` 只需覆盖普通读写（60s），不需要为模型耗时留长超时。

---

## 2. 部署架构

```
                         ┌──────────────────────────── VM（192.168.1.50）────────────────────────────┐
   浏览器 ──── :80 ────► │  Nginx                                                                     │
   （局域网任意机器）      │   ├─ /                  → /opt/ai_partner/frontend/dist  （静态直出）      │
                         │   ├─ /js/ /css/         → 同上，缺失即 404                                 │
                         │   ├─ /media/            → /opt/ai_partner/backend/media   （头像）          │
                         │   ├─ /static/           → /opt/ai_partner/backend/staticfiles              │
                         │   └─ /api/  ──proxy──►  127.0.0.1:8000  gunicorn（3 worker × 4 线程）        │
                         │                              │                    ▲                        │
                         │                              │ SQL                │ 取任务                 │
                         │                              ▼                    │                        │
                         │                        MySQL 3306          Redis 6379 ──► Celery worker ×2  │
                         │                                                      │  （调 LLM、写回复）    │
                         └────────────────────────────────────────────────────────────────────────────┘
```

| 组件 | 监听 | 对外 | 说明 |
|---|---|---|---|
| Nginx | 0.0.0.0:80 | ✅ 唯一入口 | 静态 + 反代 |
| gunicorn | 127.0.0.1:8000 | ❌ | 只允许本机，外部必须走 Nginx |
| MySQL | 127.0.0.1:3306 | ❌ | 只本机 |
| Redis | 127.0.0.1:6379 | ❌ | `/0` 缓存+Session、`/1` broker、`/2` 结果 |
| Celery worker | 无端口 | ❌ | 消费 Redis 队列 |

**端口只开 80**（和 22 用于 SSH）。8000/3306/6379 一律不要对外。

---

## 3. 环境依赖清单

### 3.1 虚拟机规格（VMware）

| 项 | 建议值 |
|---|---|
| 系统 | Ubuntu Server 22.04 / 24.04 LTS（CentOS Stream 9 亦可；注意 SELinux，见第 8 节） |
| CPU / 内存 | 2 核 / 4 GB（Celery + gunicorn + MySQL 同机，2G 会吃紧） |
| 磁盘 | 20 GB（系统 8G + 依赖 2G + 数据与媒体文件） |
| 网络 | **桥接**（推荐，VM 直接拿局域网 IP）；NAT 需在「虚拟网络编辑器 → NAT 设置 → 端口转发」把宿主端口映射到 VM 的 80 |

### 3.2 系统软件包

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-dev build-essential \
                    nginx mysql-server redis-server curl git
```

> 用 PyMySQL（纯 Python）访问 MySQL，**不需要** `libmysqlclient-dev` / 编译工具链；上面保留 `build-essential` 只是为了个别依赖的 wheel 兜底。

### 3.3 Python 依赖

见 `backend/requirements.txt`（已含生产服务器）：

```
Django==5.1.4                 # Web 框架
djangorestframework==3.15.2   # API
gunicorn==23.0.0              # 生产 WSGI 服务器（Linux）
celery==5.4.0                 # 异步任务
redis==5.2.1                  # Celery broker/backend + Django 缓存
PyMySQL==1.1.1                # MySQL 驱动（免编译）
python-dotenv==1.0.1          # 读取 .env
langchain-core==0.3.29        # Prompt / Message 组装
langchain-openai==0.3.0       # OpenAI 兼容协议（DeepSeek 同协议）
```

前端构建需要 Node.js 18+，但**建议在开发机构建后把 `frontend/dist` 传上去**，VM 上不必装 Node。

---

## 4. 首次部署（从零到可访问）

### 4.1 准备虚拟机与固定 IP

```bash
# VM 内查看 IP
ip -4 addr show | grep inet

# 建议设固定 IP（Ubuntu netplan 示例，路径按实际）
sudo nano /etc/netplan/00-installer-config.yaml
```

```yaml
network:
  version: 2
  ethernets:
    ens33:                     # 网卡名用 ip a 查
      dhcp4: false
      addresses: [192.168.1.50/24]
      routes:
        - to: default
          via: 192.168.1.1
      nameservers:
        addresses: [223.5.5.5, 119.29.29.29]
```

```bash
sudo netplan apply
sudo apt install -y openssh-server    # 方便从宿主机 scp
```

### 4.2 放代码到 `/opt/ai_partner`

目录约定（Nginx 配置里的路径就是这几个，别改）：

```
/opt/ai_partner/
├─ backend/                  # 后端源码（含 .venv、media、staticfiles）
└─ frontend/dist/            # 前端构建产物（Nginx root）
```

方式 A（有 Git 仓库）：

```bash
sudo mkdir -p /opt/ai_partner && sudo chown $USER:$USER /opt/ai_partner
git clone <你的仓库> /opt/ai_partner
```

方式 B（从开发机传，Windows 用 PowerShell / Git Bash 执行）：

```bash
# 开发机：先构建前端
cd "…/源代码/frontend" && npm run build

# 传目录（排除 .venv，它不能跨机器复制）
scp -r backend frontend/dist user@192.168.1.50:/tmp/ai_partner_upload/
ssh user@192.168.1.50 "sudo mkdir -p /opt/ai_partner && sudo cp -r /tmp/ai_partner_upload/* /opt/ai_partner/"
```

### 4.3 MySQL 建库建号

```bash
sudo mysql < /opt/ai_partner/backend/deploy/mysql-init.sql
# 记得先把脚本里的 CHANGE_ME_DB_PASSWORD 换成真实密码

# 验证
sudo mysql -e "SHOW CREATE DATABASE ai_partner\G" | grep -i charset
```

生成的表由 Django 迁移创建（`deploy/schema.sql` 只是等价参考，给 DBA 审阅用）。
两者不要同时执行，否则会撞表。

### 4.4 Redis

默认配置即可（只监听本机、受保护模式开启）。生产建议加密码：

```bash
sudo nano /etc/redis/redis.conf
#   bind 127.0.0.1 ::1
#   requirepass 你的强密码
sudo systemctl enable --now redis-server
redis-cli -a 你的强密码 ping     # → PONG
```

> 有密码时，环境变量里的 URL 要写成 `redis://:密码@127.0.0.1:6379/0`。

### 4.5 环境变量

```bash
sudo mkdir -p /etc/ai-partner
sudo install -m 640 -o root -g aipartner \
  /opt/ai_partner/backend/deploy/ai-partner.env.example \
  /etc/ai-partner/ai-partner.env
sudo nano /etc/ai-partner/ai-partner.env
```

必须改的 4 项：

| 变量 | 说明 |
|---|---|
| `DJANGO_SECRET_KEY` | `python3 -c "import secrets;print(secrets.token_urlsafe(50))"` |
| `DJANGO_ALLOWED_HOSTS` | 填 VM 的 IP（如 `192.168.1.50`），否则 Django 直接 400 |
| `DB_PASSWORD` | 与 4.3 一致 |
| `LLM_API_KEY` | 不填就设 `LLM_PROVIDER=mock`（固定模板回复，可先跑通链路） |

### 4.6 一键部署

```bash
cd /opt/ai_partner/backend
sudo bash deploy/deploy.sh
```

脚本做 7 件事（幂等，可重复执行）：

1. 建系统用户 `aipartner`（加入 `www-data` 组，供 Nginx 读头像），修目录权限
2. 建 venv 并安装 `requirements.txt`
3. 以应用身份 `migrate` + `collectstatic`
4. 安装并启动 systemd：`ai-partner-web`、`ai-partner-celery`
5. 探活 `127.0.0.1:8000/api/health/`，失败直接打印日志并中止
6. 安装 Nginx 站点配置，**禁用发行版默认站点**（否则用 IP 访问会看到 "Welcome to nginx"）
7. 打印验收命令与常用运维命令

### 4.7 验收

```bash
# VM 上
bash deploy/verify.sh

# 局域网任意机器
bash deploy/verify.sh http://192.168.1.50

# 连对话链路一起验（需要 worker 在跑）
VERIFY_CHAT=1 bash deploy/verify.sh http://192.168.1.50
```

浏览器打开 `http://192.168.1.50/`，应看到注册页（不是 Nginx 默认页、不是 502）。

---

## 5. Nginx 配置要点（`deploy/nginx.conf`）

| 配置 | 作用 | 容易踩的坑 |
|---|---|---|
| `root .../frontend/dist` + `try_files $uri $uri/ /index.html` | 前端托管与 SPA 兜底 | 路径写错 → 首页 403/404 |
| `location /js/ { try_files $uri =404; }` | JS/CSS 缺失必须 404 | 若回落到 index.html，浏览器报 `Unexpected token '<'` |
| `location /api/ { proxy_pass http://ai_partner_api; }` | 反代，**结尾不带斜杠** | 带斜杠会砍掉 `/api/` 前缀，Django 全部 404 |
| `proxy_set_header Host $host` | Django `ALLOWED_HOSTS` 校验 | 漏了会 400 DisallowedHost |
| `proxy_set_header X-Forwarded-Proto $scheme` | 将来上 HTTPS 时 Django 识别协议 | 配合 settings 的 `SECURE_PROXY_SSL_HEADER` |
| `client_max_body_size 3m` | 头像 2MB + multipart 余量 | 太小 → 413；太大 → 允许异常大包 |
| `location /media/ { alias .../backend/media/; }` | 头像直出 | `alias` 结尾**必须带斜杠**，否则路径拼接错 |
| `add_header X-Content-Type-Options ...` | 安全头 | location 里一旦写 `add_header`，server 级的不再继承；所以各 location 只用 `expires` 控缓存 |
| `expires epoch` on `/index.html` | 入口不缓存，发版刷新即生效 | 缓存了 HTML 会导致改版后仍加载旧 JS |

改完必须：

```bash
sudo nginx -t && sudo systemctl reload nginx
```

---

## 6. Celery 启动方式

### 6.1 worker（必须）

由 systemd 托管，开机自启：

```bash
sudo systemctl status ai-partner-celery
sudo journalctl -u ai-partner-celery -f        # 看任务日志
```

实际命令（见 `deploy/systemd/ai-partner-celery.service`）：

```bash
celery -A config worker --loglevel=info --concurrency=2 \
       --max-tasks-per-child=200 --time-limit=120 --soft-time-limit=100
```

- `--concurrency=2`：瓶颈在 LLM 网络往返，不在 CPU；再高只是多占内存。
- `--max-tasks-per-child=200`：定期回收进程，规避第三方库的内存泄漏。
- `--time-limit=120`：与 settings 里 `CELERY_TASK_TIME_LIMIT` 一致，卡死任务会被杀掉，前端拿到 `failed` + 安抚文案，不会永远转圈。

### 6.2 beat（当前不需要）

**结论：不要启动。** 本项目没有周期任务 —— 长期记忆抽取是"每 N 条 AI 回复"事件触发（`tasks/chat.py::_maybe_schedule_memory_extraction`），不依赖定时器。启动 beat 只会空转。

`deploy/systemd/ai-partner-celery-beat.service` 已准备好，等二期做"她主动来找你说话"（早安/深夜关心/纪念日）时：

```bash
# 1) 先在 config/celery.py 里加 beat_schedule
# 2) 再启用
sudo systemctl daemon-reload
sudo systemctl enable --now ai-partner-celery-beat
```

### 6.3 手动前台跑（排障用）

```bash
cd /opt/ai_partner/backend
set -a; . /etc/ai-partner/ai-partner.env; set +a
.venv/bin/celery -A config worker -l debug -c 1
```

---

## 7. 日常运维

### 7.1 常用命令

```bash
sudo systemctl status ai-partner-web ai-partner-celery nginx mysql redis-server
sudo systemctl restart ai-partner-web ai-partner-celery

journalctl -u ai-partner-web -f --no-pager          # Django 应用日志
journalctl -u ai-partner-celery -f --no-pager       # Celery 日志
tail -f /var/log/nginx/ai-partner.access.log        # 访问日志
tail -f /var/log/nginx/ai-partner.error.log         # Nginx 错误
```

### 7.2 发版流程

```bash
# ① 开发机：改完前端要重新构建
cd frontend && npm run build

# ② 传产物与后端代码
rsync -av --exclude .venv --exclude media --exclude db.sqlite3 \
      backend/ user@192.168.1.50:/opt/ai_partner/backend/
rsync -av frontend/dist/ user@192.168.1.50:/opt/ai_partner/frontend/dist/

# ③ VM 上：迁移 + 收静态文件 + 重启
cd /opt/ai_partner/backend
sudo bash deploy/deploy.sh --no-deps      # 跳过 pip install，快
```

> `dist` 里的 `index.html` 引用的是固定文件名（非哈希），所以 Nginx 对 HTML 设了 `expires epoch`；用户刷新即拿到新版本，不需要清缓存。

### 7.3 备份

```bash
# 数据库
mysqldump -u ai_partner -p --single-transaction --default-character-set=utf8mb4 \
  ai_partner | gzip > /var/backups/ai_partner_$(date +%F).sql.gz

# 头像文件
tar czf /var/backups/ai_partner_media_$(date +%F).tar.gz -C /opt/ai_partner/backend media
```

建议加进 crontab，每天凌晨跑一次，保留 7 天。

### 7.4 换 LLM / 调参

只改 `/etc/ai-partner/ai-partner.env`，然后 `sudo systemctl restart ai-partner-web ai-partner-celery`。
`LLM_PROVIDER=mock` 可在没有 Key 时先跑通链路（回复是固定模板）。

---

## 8. 排障速查

| 现象 | 原因 | 处理 |
|---|---|---|
| 打开 IP 看到 "Welcome to nginx!" | 发行版默认站点抢占了 80 | `sudo rm /etc/nginx/sites-enabled/default`（脚本已自动改名备份），`reload` |
| 502 Bad Gateway | gunicorn 没起 / 端口不对 | `systemctl status ai-partner-web`；`journalctl -u ai-partner-web -n 50` |
| 400 DisallowedHost | `DJANGO_ALLOWED_HOSTS` 没含该 IP | 改 env 后重启 web |
| 首页 403 / 404 | `frontend/dist` 路径不对或没构建 | `ls /opt/ai_partner/frontend/dist/index.html` |
| JS 报 `Unexpected token '<'` | JS 404 被回落成 HTML | 确认 `location /js/` 有 `try_files $uri =404` |
| 头像 403 | Nginx（www-data）读不到 media | `chown -R aipartner:www-data media && chmod -R 775 media` |
| 头像 404 | `alias` 结尾少斜杠 / `MEDIA_ROOT` 不一致 | 检查配置与 env 里的 `MEDIA_ROOT` |
| 注册后立即掉线 | 开了 HTTPS 相关 Cookie 却用 HTTP 访问 | 确认 `DJANGO_USE_HTTPS=false` 或改用 https |
| 发消息一直 pending | worker 没跑 / Redis 不通 | `systemctl status ai-partner-celery`；`redis-cli ping` |
| 发消息 500 且日志有 `ConnectionError 6379` | Redis 地址/密码错 | 核对 `REDIS_URL` / `CELERY_BROKER_URL` |
| 上传头像 413 | 超过 `client_max_body_size` | 保持 3m（业务限制 2MB，别调太大） |
| 所有 POST 403 CSRF | 把 `API_ENFORCE_CSRF` 改成了 true | 前端未实现 `X-CSRFToken`，改回 false（见 9.2） |
| MySQL 2002 / 1045 | 没启动 / 账号密码不对 | `systemctl status mysql`，用 `mysql -u ai_partner -p` 验证 |
| 中文乱码 / emoji 报错 | 库或连接不是 utf8mb4 | 见 `deploy/mysql-init.sql` |
| CentOS 下 502 且 audit 有拒绝 | SELinux 禁止 Nginx 连本地端口 | `setsebool -P httpd_can_network_connect 1` |

---

## 9. 安全建议（按优先级）

1. **不要把 8000/3306/6379 暴露到公网**。防火墙只放行 22/80：
   ```bash
   sudo ufw allow 22/tcp && sudo ufw allow 80/tcp && sudo ufw enable
   ```
2. **CSRF**：当前 `API_ENFORCE_CSRF=false`。之所以可以这样，是因为前后端**同源**（都是 80 端口），Session Cookie 是 `HttpOnly + SameSite=Lax`，跨站表单提交拿不到 Cookie。若改成 `true`，必须同步改前端 `api.ts`（非 GET 请求带 `X-CSRFToken`），否则全部 403。
3. **上 HTTPS 后**：Nginx 加 443 + 证书，并把 `DJANGO_USE_HTTPS=true`（会自动打开 `SESSION_COOKIE_SECURE`、`CSRF_COOKIE_SECURE`、HSTS、SSL 跳转）。Nginx 已透传 `X-Forwarded-Proto`，Django 侧靠 `SECURE_PROXY_SSL_HEADER` 识别，不会死循环重定向。
4. **密钥管理**：`/etc/ai-partner/ai-partner.env` 权限 `640 root:aipartner`，不要进 Git。
5. **数据库账号最小权限**：用 `ai_partner` 而非 root（`mysql-init.sql` 已如此）。
6. **限流**：公网部署建议在 Nginx 加 `limit_req`（如 `10r/s`）限制注册与发消息接口，防止刷 LLM 费用。

---

## 10. 交付物索引

```
backend/deploy/
├─ nginx.conf                        # 站点配置 → /etc/nginx/conf.d/ai-partner.conf
├─ ai-partner.env.example            # 生产环境变量 → /etc/ai-partner/ai-partner.env
├─ mysql-init.sql                    # 建库建号（表由 migrate 创建）
├─ schema.sql                        # 等价建表 SQL（参考/审阅用）
├─ deploy.sh                         # 一键部署（幂等）
├─ verify.sh                         # 部署验收（走 Nginx 全链路，18 项）
├─ systemd/
│  ├─ ai-partner-web.service         # gunicorn
│  ├─ ai-partner-celery.service      # worker
│  └─ ai-partner-celery-beat.service # 可选，当前不启用
└─ tools/nginx-lite.mjs              # 无 Nginx 环境下按同规则验证路由（开发用，勿用于生产）
```
