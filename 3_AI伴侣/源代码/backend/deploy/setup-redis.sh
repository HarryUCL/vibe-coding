#!/usr/bin/env bash
# =============================================================================
# AI 伴侣 · Redis 部署（安装 → 设密码 → 加固配置 → 回写 URL → 连通验证）
#
# 用法：
#   sudo bash deploy/setup-redis.sh                 # 幂等，可反复执行
#   sudo bash deploy/setup-redis.sh --no-install    # 只做配置（缺包直接报错）
#   sudo bash deploy/setup-redis.sh --force         # REDIS_URL 指向外部实例时也强行配本机
#
# 安全模型：
#   只监听 127.0.0.1 + requirepass。密码由脚本生成后同时写到
#   /etc/redis/ai-partner.conf 和 env 里的三个 URL（缓存 / broker / 结果后端）。
#   两处必须一致，所以重跑脚本会以 env 里的密码为准（不会把应用改坏）。
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$SCRIPT_DIR/lib.sh"

ENV_FILE="${AI_PARTNER_ENV:-/etc/ai-partner/ai-partner.env}"
DROPIN_SRC="$SCRIPT_DIR/redis-dropin.conf"
DROPIN_DST="/etc/redis/ai-partner.conf"
INCLUDE_LINE="include $DROPIN_DST"
REDIS_CONF="/etc/redis/redis.conf"

NO_INSTALL=0
FORCE=0
for arg in "$@"; do
  case "$arg" in
    --no-install) NO_INSTALL=1 ;;
    --force)      FORCE=1 ;;
    -h|--help)    sed -n '2,18p' "$0"; exit 0 ;;
    *)            die "未知参数：$arg" ;;
  esac
done

[ "$(id -u)" -eq 0 ] || die "请用 root 执行：sudo bash deploy/setup-redis.sh"
[ -f "$ENV_FILE" ] || die "缺少 $ENV_FILE（先按 deploy/README.md 4.5 生成）"

REDIS_URL="$(env_get "$ENV_FILE" REDIS_URL || true)"
BROKER_URL="$(env_get "$ENV_FILE" CELERY_BROKER_URL || true)"
RESULT_URL="$(env_get "$ENV_FILE" CELERY_RESULT_BACKEND || true)"

R_HOST="$(url_field "$REDIS_URL" host || true)";   R_HOST="${R_HOST:-127.0.0.1}"
R_PORT="$(url_field "$REDIS_URL" port || true)";   R_PORT="${R_PORT:-6379}"
if ! is_local_host "$R_HOST" && [ "$FORCE" -ne 1 ]; then
  die "REDIS_URL 指向 $R_HOST，不是本机 —— 本脚本只部署本机 Redis。
确实要用外部实例请加 --force（那样配置本机也没意义，建议直接手工改 env）。"
fi

# ---------------------------------------------------------------------------
log "1/5 安装 redis-server"
# ---------------------------------------------------------------------------
if command -v redis-server >/dev/null 2>&1; then
  sub "已安装：$(redis-server --version | head -n1 | cut -c1-60)"
elif [ "$NO_INSTALL" -eq 1 ]; then
  die "未安装 redis-server，但指定了 --no-install"
else
  apt_install redis-server
  command -v redis-server >/dev/null || die "安装后仍找不到 redis-server"
fi

UNIT=""
for candidate in redis-server redis; do
  if unit_exists "$candidate"; then UNIT="$candidate"; break; fi
done
[ -n "$UNIT" ] || die "找不到 Redis 的 systemd 单元（redis-server / redis）"
sub "systemd 单元：$UNIT"
[ -f "$REDIS_CONF" ] || die "找不到 $REDIS_CONF，无法注入配置（发行版路径不一致？）"

# ---------------------------------------------------------------------------
log "2/5 确定密码"
# ---------------------------------------------------------------------------
# 优先沿用 env 里已有的（可能写在 URL 的 :password@ 段里）
PASS="$(url_field "$REDIS_URL" pass || true)"
[ -n "$PASS" ] || PASS="$(url_field "$BROKER_URL" pass || true)"
if is_placeholder "$PASS" || [ -z "$PASS" ]; then
  PASS="$(gen_secret 28)"
  sub "已生成 28 位随机密码"
else
  sub "沿用 env 中已有的 Redis 密码"
fi

# ---------------------------------------------------------------------------
log "3/5 写配置（$DROPIN_DST）+ 注入 include"
# ---------------------------------------------------------------------------
[ -f "$DROPIN_SRC" ] || die "缺少模板 $DROPIN_SRC"
install -d -m 750 /etc/redis
# 用 | 作分隔符：密码只有字母数字，但仍避免 / 之类的意外
sed "s|__REDIS_PASSWORD__|$PASS|" "$DROPIN_SRC" > "$DROPIN_DST"
chmod 640 "$DROPIN_DST"
chown redis:redis "$DROPIN_DST" 2>/dev/null || true
sub "drop-in 已写入（含 requirepass，权限 640）"

if grep -qxF "$INCLUDE_LINE" "$REDIS_CONF"; then
  sub "$REDIS_CONF 已引用该 drop-in"
else
  cp -a "$REDIS_CONF" "$REDIS_CONF.bak.$(date +%Y%m%d%H%M%S)"
  # 必须追加到**末尾**：Redis 按出现顺序应用，放前面会被后面的默认值覆盖
  printf '\n# --- AI 伴侣：生产参数（deploy/setup-redis.sh 注入）---\n%s\n' "$INCLUDE_LINE" >> "$REDIS_CONF"
  sub "已在 $REDIS_CONF 末尾追加 include（原文件已备份）"
fi

# ---------------------------------------------------------------------------
log "4/5 重启并验证"
# ---------------------------------------------------------------------------
systemctl enable "$UNIT" >/dev/null 2>&1 || true
systemctl restart "$UNIT" || {
  journalctl -u "$UNIT" -n 40 --no-pager || true
  die "Redis 启动失败，看上面的日志"
}
wait_port 127.0.0.1 "$R_PORT" 20 || {
  journalctl -u "$UNIT" -n 40 --no-pager || true
  die "Redis 20 秒内未监听 $R_PORT"
}

PONG="$(redis-cli -h 127.0.0.1 -p "$R_PORT" -a "$PASS" --no-auth-warning ping 2>/dev/null || true)"
if [ "$PONG" != "PONG" ]; then
  warn "带密码 PING 未返回 PONG（实际：${PONG:-无响应}），回滚 include 引用"
  grep -vxF "$INCLUDE_LINE" "$REDIS_CONF" > "$REDIS_CONF.tmp" && mv "$REDIS_CONF.tmp" "$REDIS_CONF"
  systemctl restart "$UNIT" || true
  journalctl -u "$UNIT" -n 40 --no-pager || true
  die "配置未生效，已回滚到发行版默认配置。请检查 $DROPIN_DST 里的语法"
fi
sub "PING → PONG（认证生效，端口仅回环）"

# 确认淘汰策略：策略错了会在内存吃紧时丢掉待执行任务
POLICY="$(redis-cli -h 127.0.0.1 -p "$R_PORT" -a "$PASS" --no-auth-warning \
          --raw CONFIG GET maxmemory-policy 2>/dev/null | tail -n1)"
if [ "$POLICY" = "volatile-lru" ]; then
  sub "淘汰策略 volatile-lru（只淘汰带 TTL 的键，队列安全）"
else
  warn "淘汰策略为 ${POLICY:-未知}，建议 volatile-lru —— allkeys-* 会淘汰队列里的任务"
fi

# ---------------------------------------------------------------------------
log "5/5 回写 env 里的三个 URL"
# ---------------------------------------------------------------------------
DB0="$(url_field "$REDIS_URL" db || true)";    DB0="${DB0:-0}"
DB1="$(url_field "$BROKER_URL" db || true)";   DB1="${DB1:-1}"
DB2="$(url_field "$RESULT_URL" db || true)";   DB2="${DB2:-2}"

env_set "$ENV_FILE" REDIS_URL               "redis://:$PASS@127.0.0.1:$R_PORT/$DB0"
env_set "$ENV_FILE" CELERY_BROKER_URL       "redis://:$PASS@127.0.0.1:$R_PORT/$DB1"
env_set "$ENV_FILE" CELERY_RESULT_BACKEND   "redis://:$PASS@127.0.0.1:$R_PORT/$DB2"
sub "缓存/Session/短期记忆 → /$DB0，broker → /$DB1，结果 → /$DB2"

# 三个库分别探一次，确认权限与库号都对（Redis 逻辑库不需要预先创建）
for db in "$DB0" "$DB1" "$DB2"; do
  r="$(redis-cli -h 127.0.0.1 -p "$R_PORT" -a "$PASS" --no-auth-warning -n "$db" ping 2>/dev/null || true)"
  [ "$r" = "PONG" ] || die "逻辑库 /$db 不可用（$r）"
done
sub "三个逻辑库均可读写"

cat <<EOF

Redis 就绪：
  监听      127.0.0.1:$R_PORT（requirepass 已开，不对外）
  配置      $DROPIN_DST（由 $REDIS_CONF 末尾 include）
  连接串    redis://:<已写入 env>@127.0.0.1:$R_PORT/{$DB0,$DB1,$DB2}
  密码      $ENV_FILE → REDIS_URL / CELERY_BROKER_URL / CELERY_RESULT_BACKEND
EOF
