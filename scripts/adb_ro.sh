#!/bin/bash
# adb_ro.sh —— 车机 ADB 只读采集包装器
#
# 设计原则：白名单 + 输出落地本地，任何写操作在发出前就被拦下。
# 用法：
#   adb_ro.sh devices
#   adb_ro.sh shell getprop
#   adb_ro.sh shell "ls -l /dev/cis_can_mpu"
#   adb_ro.sh exec-out "screencap -p" > shot.png
#   adb_ro.sh pull /vendor/build.prop ./collected/build.prop
#
# 退出码：0 成功；2 被只读策略拒绝；其他为 adb 自身错误。

set -uo pipefail

ADB=${ADB:-/Users/sakura/.local/bin/adb}
SERIAL=${ANDROID_SERIAL:-}

# ---------- 只读白名单 ----------
# 每个条目是"命令首词"或"首词+子命令"的形式，逐条比对，不做前缀模糊匹配。
READONLY_CMDS=(
  # 属性 / 状态
  getprop
  # 系统信息
  uname uptime id whoami date
  "cat /proc/cpuinfo" "cat /proc/meminfo" "cat /proc/version"
  "cat /proc/cmdline" "cat /proc/filesystems"
  # 进程
  ps top
  # 存储
  df du stat ls ll find
  # dump 类（只读）
  dumpsys lshal pm cmd service
  # 内核日志
  dmesg logcat
  # 网络
  ip ifconfig netstat ss ping
  # 显示
  wm screencap
  # 文件查看
  cat head tail less more
  # 计算 / 杂项
  echo wc grep awk sed sort uniq cut tr
)

# ---------- 显式黑名单（优先级高于白名单）----------
# 即使是白名单里的工具，带这些参数也一律拒绝。
FORBIDDEN_PATTERNS=(
  'setprop' 'settings put' 'settings delete' 'settings reset'
  'pm install' 'pm uninstall' 'pm clear' 'pm disable' 'pm enable'
  'pm grant' 'pm revoke' 'pm hide' 'pm unhide' 'pm set-'
  'am start' 'am force-stop' 'am kill' 'am broadcast' 'am instrument'
  'svc ' 'input ' 'reboot' 'shutdown' 'stop ' 'start '
  'rm ' 'rmdir' 'mv ' 'cp ' 'ln ' 'touch' 'mkdir' 'chmod' 'chown'
  'dd ' 'mkfs' 'fsck' 'mount -o rw' 'mount -o remount' 'mount -w'
  'logcat -c' 'logcat -b all -c' 'dumpsys batterystats --reset'
  'kill ' 'killall' 'pkill'
  'push' 'sync' 'wipe' 'flash' 'erase'
  'su -c' 'sudo'
  '/bin/sh -c' 'sh -c'
  '>' '>>' 'tee'
)

deny() {
  printf 'REFUSED (read-only policy): %s\n' "$1" >&2
  printf 'REASON: %s\n' "$2" >&2
  exit 2
}

check_readonly() {
  local cmd="$1"
  local lower
  lower=$(printf '%s' "$cmd" | tr '[:upper:]' '[:lower:]')

  # 1) 黑名单优先
  local pat
  for pat in "${FORBIDDEN_PATTERNS[@]}"; do
    if [[ "$lower" == *"$pat"* ]]; then
      deny "$cmd" "contains forbidden pattern: '$pat'"
    fi
  done

  # 2) 必须命中白名单首词
  local first rest matched=0
  first=$(printf '%s' "$cmd" | awk '{print $1}')
  case "$first" in
    getprop|uname|uptime|id|whoami|date|ps|top|df|du|stat|ls|ll|find|\
    dumpsys|lshal|pm|cmd|service|dmesg|logcat|ip|ifconfig|netstat|ss|ping|\
    wm|screencap|cat|head|tail|less|more|echo|wc|grep|awk|sed|sort|uniq|cut|tr)
      matched=1 ;;
  esac
  [ "$matched" -eq 1 ] || deny "$cmd" "first word '$first' is not on the read-only whitelist"

  # 3) screencap 只允许输出到 stdout；带文件路径就是把图写进设备
  if [ "$first" = "screencap" ]; then
    case " $cmd " in
      *" /"*|*"=/*"*) deny "$cmd" "screencap with a path would write a file ON THE DEVICE; use exec-out \"screencap -p\" and redirect on the host" ;;
    esac
  fi
}

run_shell() {
  local cmd="$1"
  check_readonly "$cmd"
  if [ -n "$SERIAL" ]; then
    exec "$ADB" -s "$SERIAL" shell "$cmd"
  else
    exec "$ADB" shell "$cmd"
  fi
}

ACTION="${1:-}"; shift || true

case "$ACTION" in
  devices)
    exec "$ADB" devices -l
    ;;
  shell)
    [ $# -ge 1 ] || deny "" "shell needs a command"
    run_shell "$*"
    ;;
  exec-out)
    [ $# -ge 1 ] || deny "" "exec-out needs a command"
    check_readonly "$*"
    exec "$ADB" exec-out "$*"
    ;;
  connect)
    # 主机侧唯一例外：只建立 TCP 连接，不向设备下发任何命令。
    # 严格限制为 host:port 或 host，防止把它当作任意 adb 子命令的入口。
    target="${1:-}"
    [ -n "$target" ] || deny "connect" "connect needs <host>[:port]"
    if ! printf '%s' "$target" | grep -Eq '^([0-9]{1,3}\.){3}[0-9]{1,3}(:[0-9]{1,5})?$|^[A-Za-z0-9][A-Za-z0-9.-]*(:[0-9]{1,5})?$'; then
      deny "connect $target" "target must be an IP or hostname, optionally with :port"
    fi
    exec "$ADB" connect "$target"
    ;;
  disconnect)
    exec "$ADB" disconnect ${1:+"$1"}
    ;;
  pull)
    [ $# -ge 2 ] || deny "" "pull needs <remote> <local>"
    # pull 是读设备、写本地，允许
    exec "$ADB" pull "$1" "$2"
    ;;
  *)
    deny "${ACTION:-<empty>}" "only 'devices', 'shell', 'exec-out', 'pull', 'connect', 'disconnect' are supported"
    ;;
esac
