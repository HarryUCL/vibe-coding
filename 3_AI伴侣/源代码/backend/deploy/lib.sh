#!/usr/bin/env bash
# =============================================================================
# AI 伴侣 · 部署脚本公共函数（只定义，不执行任何动作）
# 被 deploy.sh / setup-mysql.sh / setup-redis.sh source
# =============================================================================

log()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
sub()  { printf '\033[1;34m  · %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[警告] %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31m[失败] %s\033[0m\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------------------
# 环境变量文件读写（systemd EnvironmentFile 格式：KEY=VALUE，无 export、无引号）
# ---------------------------------------------------------------------------

# env_get <file> <KEY>  → 打印值；键不存在返回 1
# 值里含 = 也不会被截断（只剥掉第一个 =）
env_get() {
  local line
  line="$(grep -E "^[[:space:]]*$2=" "$1" 2>/dev/null | tail -n 1)"
  [ -n "$line" ] || return 1
  printf '%s' "${line#*=}"
}

# env_set <file> <KEY> <VALUE>  → 原地替换；不存在则追加
# 用 python3 而不是 sed：值里可能出现 & | / 等 sed 元字符（如 API Key）
env_set() {
  python3 - "$1" "$2" "$3" <<'PY'
import os, re, sys

path, key, value = sys.argv[1], sys.argv[2], sys.argv[3]
with open(path, encoding="utf-8") as fh:
    lines = fh.read().splitlines()

pattern = re.compile(r"^\s*" + re.escape(key) + r"\s*=")
out, replaced = [], False
for line in lines:
    if pattern.match(line):
        if replaced:          # 重复键丢弃，避免 systemd 取值歧义
            continue
        out.append(f"{key}={value}")
        replaced = True
    else:
        out.append(line)
if not replaced:
    out.append(f"{key}={value}")

tmp = path + ".tmp"
with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("\n".join(out) + "\n")
os.chmod(tmp, os.stat(path).st_mode & 0o7777)
os.replace(tmp, path)
PY
}

# 是否还是占位符 / 空值 → 需要生成新凭据
is_placeholder() {
  case "${1:-}" in
    ""|CHANGE_ME*|*CHANGE_ME*|sk-CHANGE*|*your-password*|*__REDIS_PASSWORD__*) return 0 ;;
    *) return 1 ;;
  esac
}

# 生成随机密码：只用字母数字。
# 刻意不含 @ : / ? # 等字符 —— 它们要同时出现在
# redis://:PASS@host/db、mysql IDENTIFIED BY '...' 和 env 文件三种语法里，
# 带特殊字符时任何一处漏转义都会变成很难查的"密码错"。
gen_secret() {
  python3 -c 'import secrets,string,sys
a=string.ascii_letters+string.digits
print("".join(secrets.choice(a) for _ in range(int(sys.argv[1]))))' "${1:-28}"
}

# SQL 字符串转义（' 与 \）
sql_escape() { printf '%s' "$1" | sed "s/\\\\/\\\\\\\\/g; s/'/''/g"; }

# ---------------------------------------------------------------------------
# 端口 / 服务探测
# ---------------------------------------------------------------------------

# wait_port <host> <port> <超时秒>  → 通返回 0
wait_port() {
  local host="$1" port="$2" timeout="${3:-15}" i=0
  while [ "$i" -lt $((timeout * 2)) ]; do
    if (exec 3<>"/dev/tcp/$host/$port") 2>/dev/null; then
      exec 3>&- 3<&- 2>/dev/null || true
      return 0
    fi
    sleep 0.5
    i=$((i + 1))
  done
  return 1
}

# systemd 单元是否存在（不同发行版单元名不同）
unit_exists() { systemctl cat "$1" >/dev/null 2>&1; }

# 从 redis://[:pass@]host:port/db 里取字段：url_field <url> <host|port|db|pass>
url_field() {
  python3 - "$1" "$2" <<'PY'
import sys
import urllib.parse as up

url = sys.argv[1].strip()
what = sys.argv[2]
try:
    p = up.urlparse(url)
except ValueError:
    print("")
    raise SystemExit(0)
if not p.scheme:
    print("")
    raise SystemExit(0)
db = (p.path or "/0").lstrip("/") or "0"
val = {
    "host": p.hostname or "",
    "port": str(p.port or 6379),
    "db": db,
    "pass": up.unquote(p.password or ""),
}.get(what, "")
print(val)
PY
}

# ---------------------------------------------------------------------------
# 包安装（仅 Debian / Ubuntu）
# ---------------------------------------------------------------------------
APT_UPDATED=0
apt_install() {
  command -v apt-get >/dev/null 2>&1 \
    || die "本脚本按 Debian/Ubuntu 编写（找不到 apt-get）。RHEL 系请用 dnf 手工装：$*"
  export DEBIAN_FRONTEND=noninteractive
  if [ "$APT_UPDATED" -eq 0 ]; then
    sub "apt-get update"
    apt-get update -qq || warn "apt update 有报错，继续尝试安装"
    APT_UPDATED=1
  fi
  sub "apt-get install -y $*"
  apt-get install -y -qq "$@" || die "安装失败：$*。请检查网络/软件源后重试"
}

# 本机部署判断：数据层脚本只允许改本机服务
is_local_host() {
  case "${1:-}" in
    127.0.0.1|localhost|::1) return 0 ;;
    *) return 1 ;;
  esac
}
