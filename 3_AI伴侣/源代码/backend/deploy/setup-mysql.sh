#!/usr/bin/env bash
# =============================================================================
# AI 伴侣 · MySQL 接入（双模式，按 env 里的 DB_HOST 自动判定）
#
#   A. DB_HOST = 127.0.0.1 / localhost
#      → 单机模式：在本机安装 MySQL 8、写加固配置、建库建号、生成密码
#
#   B. DB_HOST = 其它 IP（当前部署形态：VM 里的 Django 连宿主机 Windows 的 MySQL）
#      → 远端模式：VM 只装客户端并校验连通性，绝不改宿主机数据库；
#        失败时打印宿主机侧要执行的清单
#
# 用法：
#   sudo bash deploy/setup-mysql.sh                 # 幂等，可反复执行
#   sudo bash deploy/setup-mysql.sh --no-install    # 不装软件包（缺客户端直接报错）
#
# 凭据来源：/etc/ai-partner/ai-partner.env 的 DB_HOST/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD
#   - 单机模式下密码是占位符 → 自动生成并写回；已是真实密码 → 只做 ALTER USER 同步
#   - 远端模式下密码必须由你填（脚本无法知道宿主机 root 口令）
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$SCRIPT_DIR/lib.sh"

ENV_FILE="${AI_PARTNER_ENV:-/etc/ai-partner/ai-partner.env}"
CNF_SRC="$SCRIPT_DIR/mysql.cnf"
CNF_DST="/etc/mysql/mysql.conf.d/zz-ai-partner.cnf"

NO_INSTALL=0
for arg in "$@"; do
  case "$arg" in
    --no-install) NO_INSTALL=1 ;;
    -h|--help)    sed -n '2,22p' "$0"; exit 0 ;;
    *)            die "未知参数：$arg" ;;
  esac
done

[ "$(id -u)" -eq 0 ] || die "请用 root 执行：sudo bash deploy/setup-mysql.sh"
[ -f "$ENV_FILE" ] || die "缺少 $ENV_FILE。先执行：
  sudo install -m 640 -o root -g aipartner deploy/ai-partner.env.example $ENV_FILE"
command -v python3 >/dev/null || die "需要 python3 来安全改写 env 文件"

DB_NAME="$(env_get "$ENV_FILE" DB_NAME || true)";  DB_NAME="${DB_NAME:-ai_partner}"
DB_USER="$(env_get "$ENV_FILE" DB_USER || true)";  DB_USER="${DB_USER:-ai_partner}"
DB_PASS="$(env_get "$ENV_FILE" DB_PASSWORD || true)"
DB_HOST="$(env_get "$ENV_FILE" DB_HOST || true)";  DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="$(env_get "$ENV_FILE" DB_PORT || true)";  DB_PORT="${DB_PORT:-3306}"

# 库名/用户名会拼进 SQL，按不可信输入收紧字符集
case "$DB_NAME" in *[!A-Za-z0-9_]*|"") die "DB_NAME 只允许字母数字下划线，当前：$DB_NAME" ;; esac
case "$DB_USER" in *[!A-Za-z0-9_]*|"") die "DB_USER 只允许字母数字下划线，当前：$DB_USER" ;; esac

# 连接探测：MYSQL_PWD 传密码（不出现在 ps 里，也不触发 -p 的告警）
mysql_app() {
  MYSQL_PWD="$DB_PASS" mysql --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" "$@"
}

# ===========================================================================
# 模式 B：远端实例（当前形态：宿主机 Windows 的 MySQL）
# ===========================================================================
remote_mode() {
  log "1/4 客户端工具"
  if command -v mysql >/dev/null 2>&1; then
    sub "已安装：$(mysql --version | head -n1 | cut -c1-60)"
  elif [ "$NO_INSTALL" -eq 1 ]; then
    die "没有 mysql 客户端，但指定了 --no-install（需要：apt install -y default-mysql-client）"
  else
    apt_install default-mysql-client
    command -v mysql >/dev/null || die "安装后仍找不到 mysql 客户端"
  fi

  log "2/4 网络连通性（$DB_HOST:$DB_PORT）"
  if ! wait_port "$DB_HOST" "$DB_PORT" 8; then
    host_side_hints "TCP 连不上"
    die "连不上 $DB_HOST:$DB_PORT。VM → 宿主机这条路上有三道门，见上面的清单"
  fi
  sub "TCP 可达"

  log "3/4 账号与库"
  if [ -z "$DB_PASS" ] || is_placeholder "$DB_PASS"; then
    die "DB_PASSWORD 还是占位符。远端 MySQL 的密码只能你填：
  sudo nano $ENV_FILE    # 把 DB_PASSWORD 改成宿主机上建号时用的密码"
  fi

  if ! mysql_app -e 'SELECT 1' >/dev/null 2>&1; then
    # 分开报错：认证失败与"库不存在"的排查方向完全不同
    if MYSQL_PWD="$DB_PASS" mysql --protocol=TCP -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER" \
         -e 'SELECT 1' 2>&1 >/dev/null | grep -qi 'Access denied'; then
      host_side_hints "认证失败（Access denied）"
      die "账号 $DB_USER 认证失败。最常见原因见上面的清单第 2、3 条
（宿主上的账号 host 段没包含 VM 网段，或 MySQL 8 的 caching_sha2_password 与客户端不兼容）"
    fi
    host_side_hints "连接异常"
    die "连接 $DB_HOST:$DB_PORT 失败，报错见上"
  fi
  sub "账号 $DB_USER 认证通过"

  charset="$(mysql_app -N -B -e \
    "SELECT DEFAULT_CHARACTER_SET_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='$DB_NAME'" 2>/dev/null || true)"
  if [ -z "$charset" ]; then
    host_side_hints "库不存在"
    die "库 $DB_NAME 不存在。在宿主机执行 deploy/mysql-host.sql（改掉里面的网段与密码）"
  fi
  [ "$charset" = "utf8mb4" ] || die "库 $DB_NAME 字符集是 $charset，必须 utf8mb4（否则 emoji 存不进去）：
  ALTER DATABASE \`$DB_NAME\` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
  sub "库 $DB_NAME 存在，字符集 utf8mb4"

  n_tables="$(mysql_app -N -B -e \
    "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$DB_NAME'" 2>/dev/null || echo 0)"
  sub "当前表数：$n_tables（0 表示还没迁移，deploy.sh 第 6 步会建）"

  log "4/4 结论"
  cat <<EOF

MySQL（远端宿主机）可用：
  地址    $DB_HOST:$DB_PORT
  库      $DB_NAME（utf8mb4）
  账号    $DB_USER

注意：VM 里没有 mysqld —— 备份、调参、重启都在宿主机做，见 deploy/README.md 第 4.3 节。
EOF
}

# 远端连不上时打印宿主机侧清单（Windows）
host_side_hints() {
  cat <<EOF

  ── 宿主机（Windows）侧检查清单 [$1] ───────────────────────────
  1) MySQL 是否只监听回环？在一台机器上执行：
       netstat -ano | findstr :3306
     看到 127.0.0.1:3306 说明只绑了本地 → 改 my.ini：
       [mysqld]
       bind-address = 0.0.0.0
     然后（管理员 PowerShell）：
       Restart-Service MySQL80            # 服务名用 Get-Service *mysql* 确认

  2) 账号的 host 段是否包含 VM 网段？
       SELECT user, host FROM mysql.user WHERE user='$DB_USER';
     VM 用 NAT 时源地址通常是 192.168.x.0/24，需要 '${DB_USER}'@'192.168.%.%'
     或 '${DB_USER}'@'%'；只建了 '${DB_USER}'@'localhost' 是连不上的。

  3) 认证插件（MySQL 8 默认 caching_sha2_password）：
       ALTER USER '${DB_USER}'@'192.168.%.%'
         IDENTIFIED WITH caching_sha2_password BY '你的密码';
     VM 侧需要 python 包 cryptography（requirements.txt 已含）；
     若宿主机是 MySQL 5.7 或想省事，也可改成 mysql_native_password。

  4) Windows 防火墙是否放行 3306（只放 VM 网段，别对公网开）：
       New-NetFirewallRule -DisplayName "MySQL from VM" -Direction Inbound \`
         -Protocol TCP -LocalPort 3306 -RemoteAddress 192.168.1.0/24 -Action Allow

  5) 从 VM 测一次裸连通：
       timeout 3 bash -c '</dev/tcp/$DB_HOST/$DB_PORT' && echo OPEN || echo CLOSED
  ───────────────────────────────────────────────────────────────

EOF
}

# ===========================================================================
# 模式 A：本机安装（单机部署时走这里，逻辑与之前一致）
# ===========================================================================
local_mode() {
  log "1/6 安装 mysql-server"
  if command -v mysqld >/dev/null 2>&1; then
    sub "已安装：$(mysqld --version 2>/dev/null | head -n1)"
  elif [ "$NO_INSTALL" -eq 1 ]; then
    die "未安装 mysqld，但指定了 --no-install"
  else
    apt_install mysql-server
    command -v mysqld >/dev/null || die "安装后仍找不到 mysqld，请检查软件源"
    sub "已安装：$(mysqld --version | head -n1)"
  fi

  log "2/6 写入 MySQL 参数（$CNF_DST）"
  [ -f "$CNF_SRC" ] || die "缺少模板 $CNF_SRC"
  install -D -m 644 "$CNF_SRC" "$CNF_DST"
  sub "已安装 drop-in 配置"

  # 用 mysqld 自己校验：版本差异（未知变量）只有它能发现
  validate_cnf() {
    if id -u mysql >/dev/null 2>&1; then
      runuser -u mysql -- mysqld --validate-config >/dev/null 2>&1
    else
      mysqld --validate-config >/dev/null 2>&1
    fi
  }

  if ! validate_cnf; then
    warn "配置校验失败，尝试去掉 mysqlx-bind-address 后重试（X Plugin 未启用）"
    sed -i '/^mysqlx-bind-address/d' "$CNF_DST"
    if ! validate_cnf; then
      mv "$CNF_DST" "$CNF_DST.rejected"
      die "MySQL 配置校验失败，已把问题文件挪到 $CNF_DST.rejected。
手工查看：mysqld --validate-config；确认无误后再放回并 restart"
    fi
  fi
  sub "配置校验通过"

  log "3/6 启动 MySQL 并等待就绪"
  systemctl enable mysql >/dev/null 2>&1 || true
  systemctl restart mysql || {
    journalctl -u mysql -n 40 --no-pager || true
    die "MySQL 启动失败，看上面的日志（常见：端口被占、innodb 参数超出内存）"
  }
  wait_port 127.0.0.1 "$DB_PORT" 30 || {
    journalctl -u mysql -n 40 --no-pager || true
    die "MySQL 30 秒内未监听 $DB_PORT"
  }
  sub "已监听 127.0.0.1:$DB_PORT"

  # root 走 unix socket + auth_socket（Ubuntu 默认），不需要密码
  mysql_root() { mysql --protocol=socket -uroot "$@"; }
  if ! mysql_root -e 'SELECT 1' >/dev/null 2>&1; then
    die "无法以 root 通过 socket 登录 MySQL。请先确认 sudo mysql -e 'SELECT 1'
若 root 设了密码，请改用 deploy/mysql-init.sql 手工建库，并在 env 里填 DB_PASSWORD"
  fi

  log "4/6 建库 / 建账号（最小权限）"
  COLLATION="$(mysql_root -N -B -e \
    "SELECT COLLATION_NAME FROM information_schema.COLLATIONS
     WHERE COLLATION_NAME IN ('utf8mb4_0900_ai_ci','utf8mb4_unicode_ci')
     ORDER BY COLLATION_NAME='utf8mb4_0900_ai_ci' DESC LIMIT 1" 2>/dev/null || true)"
  COLLATION="${COLLATION:-utf8mb4_unicode_ci}"

  if is_placeholder "$DB_PASS"; then
    DB_PASS="$(gen_secret 28)"
    env_set "$ENV_FILE" DB_PASSWORD "$DB_PASS"
    sub "已生成 28 位随机密码并写入 env（DB_PASSWORD）"
  else
    sub "沿用 env 里已有的 DB_PASSWORD"
  fi

  DB_PASS_SQL="$(sql_escape "$DB_PASS")"
  mysql_root <<SQL
CREATE DATABASE IF NOT EXISTS \`$DB_NAME\`
  CHARACTER SET utf8mb4 COLLATE $COLLATION;
CREATE USER IF NOT EXISTS '$DB_USER'@'127.0.0.1' IDENTIFIED BY '$DB_PASS_SQL';
CREATE USER IF NOT EXISTS '$DB_USER'@'localhost' IDENTIFIED BY '$DB_PASS_SQL';
ALTER USER '$DB_USER'@'127.0.0.1' IDENTIFIED BY '$DB_PASS_SQL';
ALTER USER '$DB_USER'@'localhost' IDENTIFIED BY '$DB_PASS_SQL';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES, DROP
  ON \`$DB_NAME\`.* TO '$DB_USER'@'127.0.0.1';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES, DROP
  ON \`$DB_NAME\`.* TO '$DB_USER'@'localhost';
FLUSH PRIVILEGES;
SQL
  sub "库 $DB_NAME（$COLLATION）+ 账号 $DB_USER 就绪"

  log "5/6 回写 env 连接参数"
  env_set "$ENV_FILE" DB_ENGINE mysql
  env_set "$ENV_FILE" DB_NAME   "$DB_NAME"
  env_set "$ENV_FILE" DB_USER   "$DB_USER"
  env_set "$ENV_FILE" DB_HOST   127.0.0.1
  env_set "$ENV_FILE" DB_PORT   "$DB_PORT"
  sub "已写入 DB_ENGINE=mysql DB_HOST=127.0.0.1 DB_PORT=$DB_PORT"

  log "6/6 用业务账号真实连一次"
  if mysql_app -e 'SELECT 1' >/dev/null 2>&1; then
    sub "业务账号 TCP 连接成功（127.0.0.1:$DB_PORT）"
  else
    die "业务账号连不上。常见原因：
  1) env 里 DB_PASSWORD 与库中不一致 → 重跑本脚本（会 ALTER USER 同步）
  2) 账号 host 不匹配 → SELECT user,host FROM mysql.user;"
  fi

  CHAR="$(mysql_app -N -B -e \
    "SELECT DEFAULT_CHARACTER_SET_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='$DB_NAME'" 2>/dev/null || true)"
  [ "$CHAR" = "utf8mb4" ] || warn "库默认字符集为 ${CHAR:-未知}，emoji 可能存不进去（预期 utf8mb4）"

  cat <<EOF

MySQL 就绪（本机）：
  库        $DB_NAME（$COLLATION）
  账号      $DB_USER@127.0.0.1，仅本库 DML/DDL 权限（无 GRANT、无 SUPER）
  监听      127.0.0.1:$DB_PORT（不对外）
  配置文件  $CNF_DST
  凭据      $ENV_FILE → DB_PASSWORD
EOF
}

# ===========================================================================
if is_local_host "$DB_HOST"; then
  sub "DB_HOST=$DB_HOST → 单机模式"
  local_mode
else
  sub "DB_HOST=$DB_HOST → 远端模式（VM 连宿主机 MySQL，不安装本机 mysqld）"
  remote_mode
fi
