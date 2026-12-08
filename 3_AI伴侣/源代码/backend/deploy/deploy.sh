#!/usr/bin/env bash
# =============================================================================
# AI 伴侣 · 一键部署（Ubuntu 22.04/24.04 已验证；Debian 同理）
# 用法：
#   sudo bash deploy/deploy.sh               # 全量：系统包 → MySQL → Redis → 依赖 → 迁移 → systemd → Nginx
#   sudo bash deploy/deploy.sh --no-deps     # 只更新代码/迁移/重启（发版用，不碰 apt 与 pip）
#   sudo bash deploy/deploy.sh --no-data     # 跳过 MySQL/Redis（用外部数据库时）
#   sudo bash deploy/deploy.sh --no-nginx    # 不动 Nginx 配置
#
# 前置条件（脚本会检查并提示）：
#   1. 项目已放在 /opt/ai_partner（含 backend/、frontend/dist/）
#   2. /etc/ai-partner/ai-partner.env 已按模板生成（MySQL/Redis 的密码可以留占位符，本脚本会生成）
#
# 幂等：任何一步重复执行都不会破坏已有数据（密码只在占位符时生成一次）
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(dirname "$SCRIPT_DIR")"
APP_DIR="$(dirname "$BACKEND_DIR")"

# shellcheck source=lib.sh
. "$SCRIPT_DIR/lib.sh"

APP_USER="${APP_USER:-aipartner}"
ENV_DIR="/etc/ai-partner"
ENV_FILE="$ENV_DIR/ai-partner.env"
VENV="$BACKEND_DIR/.venv"
PYTHON="${PYTHON:-python3}"

SKIP_DEPS=0
SKIP_NGINX=0
SKIP_DATA=0
for arg in "$@"; do
  case "$arg" in
    --no-deps)  SKIP_DEPS=1 ;;
    --no-data)  SKIP_DATA=1 ;;
    --no-nginx) SKIP_NGINX=1 ;;
    -h|--help)  sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "未知参数: $arg"; exit 1 ;;
  esac
done

[ "$(id -u)" -eq 0 ] || die "请用 root 执行：sudo bash deploy/deploy.sh"
[ -f "$BACKEND_DIR/manage.py" ] || die "没找到 manage.py，确认脚本在 backend/deploy 下"
[ -d "$APP_DIR/frontend/dist" ] || die "缺少 frontend/dist，先在开发机执行 cd frontend && npm run build，再把 dist 传上来"
[ -f "$ENV_FILE" ] || die "缺少 $ENV_FILE，先执行：sudo install -m 640 -o root -g $APP_USER deploy/ai-partner.env.example $ENV_FILE 然后填值"

# 容易踩的坑提前提示（不阻断，方便先跑通再收紧）
case "$(env_get "$ENV_FILE" DJANGO_ALLOWED_HOSTS || true)" in
  *192.168.1.50*|"") warn "DJANGO_ALLOWED_HOSTS 还是示例值/空 —— 改成 VM 实际 IP，否则打开页面会 400 DisallowedHost" ;;
esac
case "$(env_get "$ENV_FILE" DJANGO_SECRET_KEY || true)" in
  CHANGE_ME*|"") warn "DJANGO_SECRET_KEY 还是占位符 —— 上线前务必换成随机串" ;;
esac
if [ "$(env_get "$ENV_FILE" LLM_PROVIDER || true)" = "mock" ]; then
  warn "LLM_PROVIDER=mock：链路能跑通，但回复是固定模板（验收演示可用）"
fi

# 数据层形态：MySQL 可以在本机，也可以在宿主机/云（当前部署形态是后者）。
# Redis 始终装在本机（Session 缓存与 Celery 队列走本机回环最快）。
DB_HOST_EARLY="$(env_get "$ENV_FILE" DB_HOST || true)"
if is_local_host "${DB_HOST_EARLY:-127.0.0.1}"; then MYSQL_MODE=local; else MYSQL_MODE=remote; fi
echo "MySQL 模式：$MYSQL_MODE（DB_HOST=${DB_HOST_EARLY:-127.0.0.1}）"

# ---------------------------------------------------------------------------
log "1/10 系统用户与目录"
# ---------------------------------------------------------------------------
if ! id -u "$APP_USER" >/dev/null 2>&1; then
  useradd --system --create-home --home-dir "/home/$APP_USER" --shell /usr/sbin/nologin "$APP_USER"
  echo "已创建用户 $APP_USER"
else
  echo "用户 $APP_USER 已存在"
fi
# 追加 Web 服务器用户组：让 Nginx 能读 media/ 下由应用写入的头像
# Debian/Ubuntu 是 www-data，RHEL/CentOS 是 nginx，这里自适应
WEB_GROUP="www-data"
if ! getent group "$WEB_GROUP" >/dev/null 2>&1; then
  if getent group nginx >/dev/null 2>&1; then WEB_GROUP="nginx"; else WEB_GROUP="$(id -gn "$APP_USER")"; fi
fi
echo "Web 服务器用户组：$WEB_GROUP"
usermod -aG "$WEB_GROUP" "$APP_USER"
mkdir -p "$BACKEND_DIR/media" "$BACKEND_DIR/staticfiles" "$ENV_DIR"
chown -R "$APP_USER":"$WEB_GROUP" "$BACKEND_DIR/media" "$BACKEND_DIR/staticfiles"
chmod -R 775 "$BACKEND_DIR/media" "$BACKEND_DIR/staticfiles"
chmod 750 "$ENV_DIR"
chown root:"$APP_USER" "$ENV_FILE"
chmod 640 "$ENV_FILE"

# ---------------------------------------------------------------------------
log "2/10 系统软件包"
# ---------------------------------------------------------------------------
if [ "$SKIP_DEPS" -eq 0 ]; then
  need=()
  command -v curl >/dev/null 2>&1 || need+=(curl ca-certificates)
  command -v "$PYTHON" >/dev/null 2>&1 || need+=(python3)
  # venv 模块常被拆成独立包，缺了 `python3 -m venv` 会直接失败
  "$PYTHON" -c 'import venv, ensurepip' >/dev/null 2>&1 || need+=(python3-venv)
  if [ "$SKIP_DATA" -eq 0 ]; then
    # Redis 装本机；MySQL 只有单机模式才装服务端，远端模式只装客户端
    command -v redis-server >/dev/null 2>&1 || need+=(redis-server)
    if [ "$MYSQL_MODE" = "local" ]; then
      command -v mysqld >/dev/null 2>&1 || need+=(mysql-server)
    else
      command -v mysql >/dev/null 2>&1 || need+=(default-mysql-client)
    fi
  fi
  if [ "${#need[@]}" -gt 0 ]; then
    apt_install "${need[@]}"
  else
    echo "系统包齐全，跳过 apt"
  fi
else
  echo "跳过系统包安装（--no-deps）"
fi

# ---------------------------------------------------------------------------
if [ "$SKIP_DATA" -eq 0 ]; then
  log "3/10 MySQL（安装 / 配置 / 建库建号 / 回写密码）"
  data_args=()
  if [ "$SKIP_DEPS" -eq 1 ]; then data_args+=(--no-install); fi
  bash "$SCRIPT_DIR/setup-mysql.sh" ${data_args[@]+"${data_args[@]}"}

  log "4/10 Redis（安装 / 设密码 / 配置 / 回写 URL）"
  bash "$SCRIPT_DIR/setup-redis.sh" ${data_args[@]+"${data_args[@]}"}
else
  log "3/10 跳过 MySQL（--no-data）"
  log "4/10 跳过 Redis（--no-data）"
fi

# ---------------------------------------------------------------------------
log "5/10 Python 依赖"
# ---------------------------------------------------------------------------
if [ "$SKIP_DEPS" -eq 0 ]; then
  [ -d "$VENV" ] || "$PYTHON" -m venv "$VENV"
  "$VENV/bin/pip" install --upgrade pip -q
  "$VENV/bin/pip" install -r "$BACKEND_DIR/requirements.txt" -q
  echo "已安装：$("$VENV/bin/python" -c 'import django;print("Django",django.get_version())')"
else
  echo "跳过依赖安装"
fi

# ---------------------------------------------------------------------------
log "6/10 以应用身份执行数据库迁移"
# ---------------------------------------------------------------------------
# 用子 shell 加载 env 再 exec，避免值里带空格/特殊字符时被 shell 二次拆分
run_as_app() {
  sudo -u "$APP_USER" -H bash -c \
    "set -a; . '$ENV_FILE'; set +a; cd '$BACKEND_DIR' || exit 1; exec \"\$@\"" bash "$@"
}

run_as_app "$VENV/bin/python" manage.py migrate --noinput
run_as_app "$VENV/bin/python" manage.py collectstatic --noinput --clear
chown -R "$APP_USER":"$WEB_GROUP" "$BACKEND_DIR/staticfiles"

# ---------------------------------------------------------------------------
log "7/10 安装 systemd 单元"
# ---------------------------------------------------------------------------
install_unit() {
  # 把模板里的 Group=www-data 换成当前系统的 Web 组（CentOS 为 nginx）
  sed "s/^Group=www-data$/Group=$WEB_GROUP/" "$SCRIPT_DIR/systemd/$1.service" \
    > "/etc/systemd/system/$1.service"
  chmod 644 "/etc/systemd/system/$1.service"
}
for unit in ai-partner-web ai-partner-celery ai-partner-celery-beat; do
  install_unit "$unit"
done
systemctl daemon-reload
systemctl enable ai-partner-web ai-partner-celery >/dev/null
systemctl restart ai-partner-web ai-partner-celery
sleep 2

# ---------------------------------------------------------------------------
log "8/10 健康检查（Django 本机 8000）"
# ---------------------------------------------------------------------------
ok=0
for _ in $(seq 1 15); do
  if curl -fsS --max-time 2 http://127.0.0.1:8000/api/health/ >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "$ok" -ne 1 ]; then
  warn "8000 未就绪，最近日志："
  journalctl -u ai-partner-web -n 30 --no-pager || true
  die "Django 启动失败，先解决上面的报错再继续"
fi
echo "Django OK：$(curl -fsS http://127.0.0.1:8000/api/health/)"

# ---------------------------------------------------------------------------
if [ "$SKIP_NGINX" -eq 0 ]; then
  log "9/10 安装 Nginx 站点配置"
  command -v nginx >/dev/null || apt_install nginx
  install -m 644 "$SCRIPT_DIR/nginx.conf" /etc/nginx/conf.d/ai-partner.conf

  # 关键：发行版自带的默认站点会抢占 80 端口的默认 server，
  # 留着它，用 IP 访问就会命中「Welcome to nginx」而不是我们的站点。
  for f in /etc/nginx/sites-enabled/default /etc/nginx/conf.d/default.conf; do
    if [ -e "$f" ]; then
      mv "$f" "$f.bak.$(date +%Y%m%d%H%M%S)"
      echo "已禁用默认站点：$f"
    fi
  done

  nginx -t
  systemctl enable nginx >/dev/null 2>&1 || true
  systemctl reload nginx
  echo "Nginx 已重载"
else
  log "9/10 跳过 Nginx"
fi

# ---------------------------------------------------------------------------
log "10/10 收尾"
# ---------------------------------------------------------------------------
systemctl --no-pager --lines=0 status ai-partner-web ai-partner-celery || true
cat <<'EOF'

部署完成。验收：
  bash deploy/verify.sh                     # 本机走 Nginx 全链路（含 MySQL/Redis）
  bash deploy/verify.sh http://<VM_IP>      # 从任意机器验证
  VERIFY_CHAT=1 bash deploy/verify.sh       # 追加对话链路（需 worker 在跑）

常用命令：
  journalctl -u ai-partner-web -f           # Django 日志
  journalctl -u ai-partner-celery -f        # Celery 日志
  journalctl -u mysql -n 50                 # MySQL 日志
  journalctl -u redis-server -n 50          # Redis 日志
  tail -f /var/log/nginx/ai-partner.access.log
  systemctl restart ai-partner-web ai-partner-celery
EOF
