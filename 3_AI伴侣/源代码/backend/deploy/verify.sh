#!/usr/bin/env bash
# =============================================================================
# AI 伴侣 · 部署验收脚本
#
# 用法：
#   bash deploy/verify.sh                        # 本机走 Nginx（http://127.0.0.1）
#   bash deploy/verify.sh http://192.168.1.50    # 从任意机器验证
#   VERIFY_CHAT=1 bash deploy/verify.sh          # 追加对话链路（需要 Celery worker 在跑）
#
# 依赖 curl + python3；第 6 节（MySQL / Redis）额外用到 mysql / redis-cli，
# 缺客户端或换机器验收时自动跳过，不判失败。
# 不改动任何数据（注册的是随机用户名，可安全重复执行）
# =============================================================================
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$SCRIPT_DIR/lib.sh"

BASE="${1:-http://127.0.0.1}"
BASE="${BASE%/}"
CHAT="${VERIFY_CHAT:-0}"

TMP="$(mktemp -d)"
JAR="$TMP/cookies.txt"
trap 'rm -rf "$TMP"' EXIT

pass=0
fail=0
ok()   { printf '  \033[32m✓\033[0m %s\n' "$*"; pass=$((pass+1)); }
bad()  { printf '  \033[31m✗\033[0m %s\n' "$*"; fail=$((fail+1)); }
head_() { printf '\n\033[1m%s\033[0m\n' "$*"; }

# code <method> <path> [curl 额外参数...] → 只输出 HTTP 状态码
code() {
  local method="$1" path="$2"; shift 2
  curl -s -o /dev/null -w '%{http_code}' -X "$method" "$@" --max-time 20 "$BASE$path"
}

# body <method> <path> [curl 额外参数...] → 只输出响应体
body() {
  local method="$1" path="$2"; shift 2
  curl -s -X "$method" "$@" --max-time 20 "$BASE$path"
}

json_get() { python3 -c "import sys,json;d=json.load(sys.stdin);print(eval('d'+sys.argv[1],{'d':d}))" "$1" 2>/dev/null; }

head_ "0. 服务连通性  ($BASE)"
if curl -s -o /dev/null --max-time 5 "$BASE/api/health/"; then
  ok "Nginx 可连接"
else
  bad "连不上 $BASE —— 检查 nginx 是否启动、VM 防火墙是否放行 80"
  printf '\n验收中止。\n'; exit 1
fi

head_ "1. 前端静态托管（Nginx 直出 dist）"
home="$(body GET /)"
if printf '%s' "$home" | grep -q 'id="app"'; then ok "GET / 返回前端入口 HTML"; else bad "GET / 不是前端页面（可能还是 Nginx 默认页，或 dist 路径不对）"; fi
if printf '%s' "$home" | grep -q 'js/app.js'; then ok "入口引用了 js/app.js"; else bad "入口未引用 js/app.js，构建产物可能不完整"; fi

ct="$(curl -s -o /dev/null -w '%{http_code} %{content_type}' --max-time 10 "$BASE/js/app.js")"
case "$ct" in
  200*javascript*) ok "GET /js/app.js → $ct" ;;
  *) bad "GET /js/app.js → $ct（应为 200 + javascript）" ;;
esac

ct="$(curl -s -o /dev/null -w '%{http_code} %{content_type}' --max-time 10 "$BASE/css/main.css")"
case "$ct" in
  200*text/css*) ok "GET /css/main.css → $ct" ;;
  *) bad "GET /css/main.css → $ct（应为 200 + text/css）" ;;
esac

# 关键回归：不存在的静态文件必须 404，不能回落到 index.html
c="$(code GET /js/__not_exist__.js)"
if [ "$c" = "404" ]; then ok "缺失的 JS 返回 404（未误回落成 HTML）"; else bad "缺失的 JS 返回 $c，应 404 —— 检查 location /js/ 是否写了 try_files \$uri =404"; fi

c="$(code GET /some/deep/link)"
if [ "$c" = "200" ]; then ok "前端路由兜底返回 200"; else bad "前端路由兜底返回 $c"; fi

head_ "2. API 反向代理（/api/ → gunicorn）"
h="$(body GET /api/health/)"
if printf '%s' "$h" | grep -q '"status"'; then ok "GET /api/health/ → $(printf '%s' "$h" | head -c 120)"; else bad "GET /api/health/ 异常：$(printf '%s' "$h" | head -c 200)"; fi

c="$(code GET /api/)"
if [ "$c" = "200" ]; then ok "GET /api/ 接口索引可访问"; else bad "GET /api/ → $c"; fi

# 未登录必须是 401 且为 JSON（说明真的到了 Django，而不是 Nginx 错误页）
resp="$(curl -s -w '\n%{http_code}' --max-time 10 "$BASE/api/partner/")"
c="$(printf '%s' "$resp" | tail -n1)"
b="$(printf '%s' "$resp" | sed '$d')"
if [ "$c" = "401" ] && printf '%s' "$b" | grep -q '"code"'; then
  ok "未登录访问 /api/partner/ → 401 + JSON 女友口吻文案"
else
  bad "未登录访问 /api/partner/ → $c（应为 401 JSON；若为 502 说明后端没起）"
fi

head_ "3. 会话 Cookie（同源 + Nginx 透传）"
body GET /api/auth/session/ -c "$JAR" >/dev/null
if grep -q 'sessionid' "$JAR" 2>/dev/null || [ -s "$JAR" ]; then
  ok "Nginx 未吞掉 Set-Cookie"
else
  bad "没拿到任何 Cookie，检查 proxy_set_header / 是否被中间层改写"
fi

head_ "4. 注册 → 建女友 → 头像（multipart 经 Nginx）"
USERNAME="verify_$(date +%s)_$RANDOM"
reg="$(body POST /api/auth/register/ -c "$JAR" -b "$JAR" -H 'Content-Type: application/json' \
      -d "{\"username\":\"$USERNAME\",\"password\":\"Verify123!\"}")"
if printf '%s' "$reg" | grep -q '"username"'; then
  ok "注册成功：$USERNAME"
else
  bad "注册失败：$(printf '%s' "$reg" | head -c 200)"
fi

# 1x1 透明 PNG（真正的 PNG 文件头，能过服务端魔数校验）
printf '%s' 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==' \
  | base64 -d > "$TMP/avatar.png"

part="$(body POST /api/partner/ -c "$JAR" -b "$JAR" \
        -F "name=验收小雅" -F "personality=gentle" -F "avatar=@$TMP/avatar.png;type=image/png")"
avatar_url="$(printf '%s' "$part" | json_get "['partner']['avatar_url']")"
if [ -n "$avatar_url" ]; then
  ok "创建女友成功，头像地址：$avatar_url"
  if [ "${avatar_url#http}" != "$avatar_url" ]; then
    media_status="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$avatar_url")"
  else
    media_status="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$BASE$avatar_url")"
  fi
  if [ "$media_status" = "200" ]; then ok "头像经 /media/ 可访问（200）"; else bad "头像访问返回 $media_status —— 检查 location /media/ 的 alias 与目录权限"; fi
else
  bad "创建女友失败：$(printf '%s' "$part" | head -c 300)"
fi

# 业务错误也要是「女友口吻」：重复创建应 409
dup="$(body POST /api/partner/ -b "$JAR" -F 'name=第二个' -F 'personality=shy' -F "avatar=@$TMP/avatar.png;type=image/png")"
if printf '%s' "$dup" | grep -q '"code"'; then
  ok "重复创建被拒并返回结构化错误：$(printf '%s' "$dup" | json_get "['code']")"
else
  bad "重复创建未返回预期错误：$(printf '%s' "$dup" | head -c 200)"
fi

head_ "5. 上传体积上限（Nginx client_max_body_size）"
dd if=/dev/zero of="$TMP/big.png" bs=1M count=4 status=none 2>/dev/null
# -H 'Expect:' 关掉 100-continue，确保拿到的是最终 413 而不是中间状态码
c="$(code POST /api/partner/avatar/ -b "$JAR" -H 'Expect:' -F "avatar=@$TMP/big.png;type=image/png")"
if [ "$c" = "413" ]; then
  ok "4MB 上传被 Nginx 拦截（413），与 client_max_body_size 3m 一致"
else
  bad "4MB 上传返回 $c（预期 413；若为 400 说明请求打到了 Django，检查 client_max_body_size）"
fi

# ---------------------------------------------------------------------------
head_ "6. 数据层（MySQL / Redis）"
# ---------------------------------------------------------------------------
# 只在部署机上做：从别的机器验收时读不到 env，也没有客户端，跳过而不是判失败
ENV_FILE="${AI_PARTNER_ENV:-/etc/ai-partner/ai-partner.env}"
if [ ! -r "$ENV_FILE" ]; then
  printf '  \033[33m-\033[0m 跳过：读不到 %s（从其他机器验收时属正常）\n' "$ENV_FILE"
elif ! command -v mysql >/dev/null 2>&1 && ! command -v redis-cli >/dev/null 2>&1; then
  printf '  \033[33m-\033[0m 跳过：本机没有 mysql / redis-cli 客户端\n'
else
  DB_HOST="$(env_get "$ENV_FILE" DB_HOST || true)"; DB_HOST="${DB_HOST:-127.0.0.1}"
  DB_PORT="$(env_get "$ENV_FILE" DB_PORT || true)"; DB_PORT="${DB_PORT:-3306}"
  DB_NAME="$(env_get "$ENV_FILE" DB_NAME || true)"; DB_NAME="${DB_NAME:-ai_partner}"
  DB_USER="$(env_get "$ENV_FILE" DB_USER || true)"; DB_USER="${DB_USER:-ai_partner}"
  DB_PASSWORD="$(env_get "$ENV_FILE" DB_PASSWORD || true)"

  dbq() {
    MYSQL_PWD="$DB_PASSWORD" mysql --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" \
      -N -B -e "$1" 2>/dev/null
  }

  if ! command -v mysql >/dev/null 2>&1; then
    printf '  \033[33m-\033[0m 跳过 MySQL 检查（无客户端）\n'
  elif [ -z "$DB_PASSWORD" ] || is_placeholder "$DB_PASSWORD"; then
    bad "MySQL：DB_PASSWORD 未配置（还是占位符）—— 执行 sudo bash deploy/setup-mysql.sh"
  elif ! MYSQL_PWD="$DB_PASSWORD" mysqladmin --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" \
        -u "$DB_USER" ping >/dev/null 2>&1; then
    bad "MySQL：业务账号 $DB_USER@$DB_HOST:$DB_PORT 连不上（密码错 / 服务没起 / 只允许 socket）"
  else
    ok "MySQL 业务账号可连接（$DB_USER@$DB_HOST:$DB_PORT）"

    charset="$(dbq "SELECT DEFAULT_CHARACTER_SET_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='$DB_NAME'")"
    if [ "$charset" = "utf8mb4" ]; then
      ok "库 $DB_NAME 字符集 utf8mb4（emoji 可存）"
    else
      bad "库 $DB_NAME 字符集为 ${charset:-不存在}，应为 utf8mb4"
    fi

    tables="$(dbq "SELECT table_name FROM information_schema.tables
                   WHERE table_schema='$DB_NAME'
                     AND table_name IN ('accounts_user','partners_partner','chat_session','chat_message','memories_memory')")"
    n_tables="$(printf '%s' "$tables" | grep -c . || true)"
    if [ "$n_tables" -ge 5 ]; then
      ok "业务表已建齐（5/5）"
    else
      missing=""
      for t in accounts_user partners_partner chat_session chat_message memories_memory; do
        printf '%s\n' "$tables" | grep -qx "$t" || missing="$missing $t"
      done
      bad "缺表：${missing:-?}（在 backend 下执行 .venv/bin/python manage.py migrate）"
    fi

    who="$(dbq 'SELECT CURRENT_USER()')"
    case "$who" in
      root@*) bad "应用在用 root 连库（$who）—— 应为业务账号，见 setup-mysql.sh" ;;
      "")     bad "无法获取当前数据库用户（权限不足？）" ;;
      *)      ok "连接身份 $who（非 root，最小权限）" ;;
    esac

    # 最小权限：能写业务表，但拿不到 GRANT/SUPER，也不是全局 ALL
    grants="$(dbq 'SHOW GRANTS FOR CURRENT_USER()')"
    if printf '%s' "$grants" | grep -q 'WITH GRANT OPTION'; then
      bad "业务账号带 WITH GRANT OPTION —— 权限过大，收回后重跑 setup-mysql.sh"
    elif printf '%s' "$grants" | grep -qE 'GRANT ALL PRIVILEGES ON \*\.\*'; then
      bad "业务账号是全局 ALL PRIVILEGES —— 应只授 $DB_NAME 的 DML/DDL"
    elif printf '%s' "$grants" | grep -q 'INSERT'; then
      ok "业务账号权限最小化（仅 $DB_NAME 的 DML/DDL，无 GRANT/SUPER）"
    else
      bad "业务账号缺少 INSERT 权限：$(printf '%s' "$grants" | head -n 2)"
    fi
  fi

  # ---------- Redis ----------
  R_URL="$(env_get "$ENV_FILE" REDIS_URL || true)"
  BROKER_URL="$(env_get "$ENV_FILE" CELERY_BROKER_URL || true)"
  if ! command -v redis-cli >/dev/null 2>&1; then
    printf '  \033[33m-\033[0m 跳过 Redis 检查（无客户端）\n'
  elif [ -z "$R_URL" ]; then
    bad "Redis：REDIS_URL 未配置 —— 执行 sudo bash deploy/setup-redis.sh"
  else
    R_HOST="$(url_field "$R_URL" host)"; R_PORT="$(url_field "$R_URL" port)"
    R_PASS="$(url_field "$R_URL" pass)"; R_DB="$(url_field "$R_URL" db)"
    B_DB="$(url_field "$BROKER_URL" db)"

    rcli() { redis-cli -h "$R_HOST" -p "$R_PORT" -a "$R_PASS" --no-auth-warning "$@" 2>/dev/null; }

    if [ -z "$R_PASS" ]; then
      bad "Redis：URL 里没有密码（生产必须 requirepass，否则同机任意进程都能读写队列）"
    elif [ "$(rcli ping)" = "PONG" ]; then
      ok "Redis 认证通过（$R_HOST:$R_PORT，库 /$R_DB）"
      # 反向确认：不带密码必须被拒
      if redis-cli -h "$R_HOST" -p "$R_PORT" ping 2>/dev/null | grep -qi NOAUTH; then
        ok "未认证访问被拒（NOAUTH）"
      else
        bad "Redis 无密码也能访问 —— requirepass 未生效"
      fi
      policy="$(rcli --raw CONFIG GET maxmemory-policy | tail -n1)"
      case "$policy" in
        volatile-lru) ok "淘汰策略 volatile-lru（队列键无 TTL，不会被淘汰）" ;;
        "")           bad "读不到 maxmemory-policy（CONFIG 被 disable？）" ;;
        *)            bad "淘汰策略为 $policy —— allkeys-* 会把待执行任务淘汰掉，应为 volatile-lru" ;;
      esac
      maxmem="$(rcli --raw CONFIG GET maxmemory | tail -n1)"
      if [ "${maxmem:-0}" -gt 0 ] 2>/dev/null; then
        ok "内存上限已设（$(numfmt --to=iec "$maxmem" 2>/dev/null || echo "$maxmem" B)）"
      else
        bad "maxmemory=0（无上限）—— 4G 机器上会被 Redis 吃满，建议 256MB"
      fi
      if [ "$(rcli -n "$B_DB" ping)" = "PONG" ]; then
        ok "Celery broker 逻辑库 /$B_DB 可用（队列深度 $(rcli -n "$B_DB" llen celery)）"
      else
        bad "broker 逻辑库 /$B_DB 不可用 —— 检查 CELERY_BROKER_URL"
      fi
    else
      bad "Redis 认证失败（$R_HOST:$R_PORT）—— env 里的密码与 requirepass 不一致，重跑 setup-redis.sh"
    fi
  fi
fi

if [ "$CHAT" = "1" ]; then
  head_ "7. 对话链路（202 + Celery + 轮询）"
  send="$(body POST /api/chat/messages/ -b "$JAR" -H 'Content-Type: application/json' \
          -d '{"content":"验收消息：你好呀"}')"
  task_id="$(printf '%s' "$send" | json_get "['task_id']")"
  if [ -n "$task_id" ]; then
    ok "发消息返回 task_id：$task_id（接口未被 AI 阻塞）"
    result=""
    for _ in $(seq 1 30); do
      result="$(body GET "/api/chat/messages/task/$task_id/" -b "$JAR")"
      st="$(printf '%s' "$result" | json_get "['status']")"
      [ "$st" = "done" ] || [ "$st" = "failed" ] && break
      sleep 2
    done
    st="$(printf '%s' "$result" | json_get "['status']")"
    if [ "$st" = "done" ]; then
      ok "Celery 生成完成：$(printf '%s' "$result" | json_get "['message']['content']" | head -c 60)"
    elif [ "$st" = "failed" ]; then
      bad "任务失败（看 journalctl -u ai-partner-celery）：$(printf '%s' "$result" | json_get "['error_copy']")"
    else
      bad "轮询 60 秒未完成（status=$st）—— worker 没消费队列？检查 redis 与 ai-partner-celery"
    fi
  else
    bad "发消息未返回 task_id：$(printf '%s' "$send" | head -c 200)"
  fi
fi

head_ "结果"
printf '  通过 %d 项，失败 %d 项\n' "$pass" "$fail"
if [ "$fail" -eq 0 ]; then
  printf '  \033[32m全部通过，前端与 API 均已通过 Nginx 正常对外服务。\033[0m\n'
  exit 0
fi
printf '  \033[31m存在失败项，按上面的提示排查。\033[0m\n'
exit 1
