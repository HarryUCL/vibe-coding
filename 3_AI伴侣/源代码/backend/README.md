# AI 女友对话机器人 — 后端（第一阶段）

Django + DRF + Celery + LangChain + MySQL + Redis。对应 PRD：`AI伴侣项目PRD.docx` v1.0。

前端（原生 TypeScript + HTML + CSS，无框架）在同级 `frontend/`，构建后由本服务托管在 `/`。

## 1. 快速启动

```bash
# ① 后端
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows；Linux: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env              # 按实际情况改数据库/Redis/LLM

# ② 前端（只需一次，改前端代码后重跑 npm run build）
cd ../frontend
npm install
npm run build
cd ../backend
```

创建数据库（MySQL 8，utf8mb4）：

```bash
mysql -u root -p -e "CREATE DATABASE ai_partner CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

建表（二选一）：

```bash
python manage.py migrate                      # 推荐：Django 迁移建表
# 或：mysql -u root -p ai_partner < deploy/schema.sql （纯 SQL 版，字段与迁移一致）
```

启动：

```bash
python manage.py runserver 8000                       # 打开 http://127.0.0.1:8000/ 就是前端页面
celery -A config worker -l info -P solo              # Windows 用 solo；Linux 去掉 -P solo，-c 1 保证顺序
```

> `/` 是前端 SPA（读取 `frontend/dist`），`/api/` 是接口索引，`/api/health/` 是探活。
> 未构建前端时 `/` 会返回一个提示页（503），写明构建命令，而不是 404。

> 本地没 Redis / 没 LLM Key 也能跑通全链路：`.env` 里设
> `DB_ENGINE=sqlite`、`CELERY_TASK_ALWAYS_EAGER=true`、`LLM_PROVIDER=mock`。
>
> 说明：`CELERY_TASK_ALWAYS_EAGER=true` 时，broker / result backend 会被强制改成内存实现
> （`memory://`、`cache+memory://`），`.env` 里的 Redis 地址被忽略——因为 Celery 读
> `CELERY_*` 环境变量的优先级高于 Django settings，不强制覆盖会在任务写结果时连 Redis 报 `ConnectionError`。
> 要跑真实异步队列，把 `CELERY_TASK_ALWAYS_EAGER` 改成 `false`，Redis 必须可用。

## 2. 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 前端页面（SPA 入口） |
| GET | `/api/` | 接口索引（JSON 清单） |
| POST | `/api/auth/register/` | 注册（用户名唯一、PBKDF2 加密、注册即登录） |
| POST | `/api/auth/login/` | 登录（Session） |
| POST | `/api/auth/logout/` | 登出 |
| GET | `/api/auth/me/` | 当前用户 + `has_partner`（未登录 401） |
| GET | `/api/auth/session/` | 登录态探测（匿名 200 + `authenticated: false`） |
| GET | `/api/partner/` | 我的女友 |
| POST | `/api/partner/` | 创建女友（multipart：`name` / `personality` / `avatar`） |
| POST | `/api/partner/avatar/` | 换头像 |
| GET | `/api/chat/sessions/` | 会话列表 |
| POST | `/api/chat/sessions/` | 新建会话 |
| GET | `/api/chat/sessions/{id}/messages/?after_id=` | 消息（首次取最近 50 条，`after_id` 增量） |
| POST | `/api/chat/messages/` | 发消息 → **202** + `task_id` |
| GET | `/api/chat/messages/task/{task_id}/` | 任务状态 `pending/generating/done/failed` |
| GET | `/api/memories/` | 长期记忆列表 |
| DELETE | `/api/memories/{id}/` | 删除一条记忆 |
| GET | `/api/health/` | 探活 |

`personality` 取值：`gentle`(温柔体贴) / `fiery`(火爆任性) / `sassy`(毒舌犀利) / `shy`(害羞粘人)。

错误响应统一为：

```json
{"code": "AVATAR_TOO_LARGE", "message": "照片有点太大啦，我捧不住…换一张 2MB 以内的给我好不好？", "detail": null}
```

`message` 永远是女友口吻（按该用户女友的性格从 PRD 9.3 文案表取），`detail` 仅 DEBUG 返回。

### curl 示例

```bash
# 注册（自动登录，保存 cookie）
curl -c ck.txt -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"Passw0rd!"}' http://127.0.0.1:8000/api/auth/register/

# 建女友
curl -b ck.txt -c ck.txt -F "name=小雅" -F "personality=gentle" \
  -F "avatar=@avatar.png;type=image/png" http://127.0.0.1:8000/api/partner/

# 发消息（立即返回 task_id）
curl -b ck.txt -H "Content-Type: application/json" \
  -d '{"content":"我叫小林，我喜欢猫"}' http://127.0.0.1:8000/api/chat/messages/

# 轮询回复
curl -b ck.txt http://127.0.0.1:8000/api/chat/messages/task/<task_id>/
```

## 3. 实现要点

- **异步不阻塞**：发消息接口只做「存库 + 投递任务 + 返回 task_id」，LLM 调用在 Celery worker 里；失败重试 2 次（3s/6s 退避），最终失败返回 `status=failed` + 女友口吻 `error_copy`，不落脏数据。
- **短期记忆**：Redis List 存当前会话最近 `SHORT_TERM_ROUNDS=10` 轮（20 条），默认 TTL 3 天；Redis 不可用时自动回落 MySQL 回溯，不影响正确性。
- **长期记忆**：每 `MEMORY_EXTRACT_EVERY=2` 条 AI 回复触发一次抽取任务，LLM 输出 JSON 事实 → 去重后落 `memories_memory`；对话前按关键词在 **SQL 层**过滤召回（不做全表捞出后过滤），命中不足补最近记忆，最多注入 `MEMORY_INJECT_LIMIT=5` 条。
- **数据隔离**：所有查询以 `request.user` 过滤；越权访问与他人不存在同样返回 404，避免探测。
- **一人一女友**：`Partner.user` 为 OneToOne，库层唯一约束 + 应用层 409，双保险。
- **头像安全**：按文件魔数校验真实格式（改扩展名绕不过），≤2MB，落盘文件名用 uuid（无路径穿越）。

## 4. 测试

```bash
python manage.py test --settings=config.settings_test
```

45 个用例，覆盖：注册/登录/登出、4 种性格建女友、命名与头像校验、对话全链路（202 → 轮询 done）、消息分页取最新、AI 失败安抚文案、短期窗口上限、长期记忆抽取与召回、跨用户数据隔离、匿名拦截、前端托管与静态资源路径穿越。
测试用 sqlite + mock 模型 + Celery 同步执行，不依赖 MySQL/Redis/LLM。

前端另有真实浏览器端到端脚本（见 `frontend/README.md` 的 `npm run smoke`）。

## 5. 已知限制

1. 长期记忆召回是**关键词匹配**（中文 2-gram），不是向量检索 —— 语义相近但用词不同的问法可能召回不到。后续可换 pgvector / Milvus 或 LangChain VectorStore。
2. `LLM_PROVIDER=mock` 只是联调替身，回复为固定模板；接真实模型请在 `.env` 填 `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`。
3. `API_ENFORCE_CSRF=false` 是本项目的默认值。前后端同源部署（Nginx 一个 80 端口），Session Cookie 为 `HttpOnly + SameSite=Lax`，跨站提交拿不到 Cookie。**如果改成 true，必须同步改前端 `api.ts` 注入 `X-CSRFToken`**，否则所有 POST 返回 403。
4. 性格创建后不可切换（PRD X-03 与 RK-03），未做多女友。
5. 前端用 task 轮询 + 本地队列实现「正在输入」与排队；多端同步需要 SSE/WebSocket，本期未做。

## 6. 生产部署

VMware + Nginx + gunicorn + Celery + Redis + MySQL 的完整方案见 **[`deploy/README.md`](deploy/README.md)**，含：

- 页面清单与接口调用关系
- 架构与端口规划（只对外开 80）
- Nginx 站点配置（静态直出 + `/api/` 反代 + `/media/` 头像）
- systemd 单元（gunicorn / Celery worker；beat 当前不需要）
- 一键部署脚本 `deploy.sh` 与验收脚本 `verify.sh`

最短路径：

```bash
# VM 上（代码已在 /opt/ai_partner，前端 dist 已就位，MySQL/Redis 已起）
sudo install -m 640 -o root -g aipartner deploy/ai-partner.env.example /etc/ai-partner/ai-partner.env
sudo nano /etc/ai-partner/ai-partner.env       # 填 SECRET_KEY / ALLOWED_HOSTS / DB / LLM
sudo bash deploy/deploy.sh
bash deploy/verify.sh                          # 18 项检查，全绿即上线
```
