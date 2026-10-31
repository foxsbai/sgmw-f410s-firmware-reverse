#!/bin/bash
# collect_adb.sh —— 车机 ADB 只读采集脚本骨架
#
# 设计原则：
#   1. 所有设备命令一律经 adb_ro.sh 发出，本脚本不直接调用 adb；
#   2. 默认 dry-run，只打印将要执行的命令；必须显式 --execute 才连设备；
#   3. 不执行任何写操作（setprop / settings / pm install / logcat -c / ...）；
#   4. 每条命令的原文、退出码、耗时、大小、sha256 写入 index.tsv。
#
# 用法：
#   scripts/collect_adb.sh                      # dry-run，全部组
#   scripts/collect_adb.sh --execute            # 真正采集（A–J）
#   scripts/collect_adb.sh --execute --areas A,B,C,F
#   scripts/collect_adb.sh --execute --pull-apks
#   RUN=collected/20261031-1900 scripts/collect_adb.sh --execute
#
# 环境变量：
#   RO   包装器路径，默认 ~/.codewhale/scripts/car/adb_ro.sh
#   RUN  输出目录，默认 collected/YYYYMMDD-HHMM
#   ANDROID_SERIAL  多设备时指定序列号

set -uo pipefail

RO=${RO:-$HOME/.codewhale/scripts/car/adb_ro.sh}
RUN=${RUN:-collected/$(date +%Y%m%d-%H%M)}
MODE=dry-run
PULL_APKS=0
SCREENSHOT=0
SELF_TEST=0
AREAS="A B C D E F G H I J"

usage() {
    sed -n '2,24p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
}

while [ $# -gt 0 ]; do
    case "$1" in
        --execute) MODE=execute ;;
        --dry-run) MODE=dry-run ;;
        --pull-apks) PULL_APKS=1 ;;
        --with-screenshot) SCREENSHOT=1 ;;
        --self-test) SELF_TEST=1 ;;
        --areas)
            [ $# -ge 2 ] || { echo "--areas needs a value" >&2; exit 1; }
            AREAS=$(printf '%s' "$2" | tr ',' ' ')
            shift
            ;;
        --run)
            [ $# -ge 2 ] || { echo "--run needs a value" >&2; exit 1; }
            RUN=$2
            shift
            ;;
        -h|--help) usage ;;
        *) echo "unknown argument: $1" >&2; exit 1 ;;
    esac
    shift
done

TSV="$RUN/index.tsv"
SERIAL=${ANDROID_SERIAL:-}
STARTED_AT=""
ENDED_AT=""

log() { printf '%s\n' "$*"; }

# 本脚本自己的第二道门：包装器只看首词，这里拒绝复合命令/重定向/
# 已知写形态，并限制管道右侧。所有设备命令都必须先过 validate_cmd。
# 只读命令白名单：管道右侧可用（screencap 除外，它只允许作为首命令）。
is_pipe_safe() {
    case "$1" in
        getprop|uname|uptime|id|whoami|date|ps|top|df|du|stat|ls|ll|find|\
        dumpsys|lshal|pm|cmd|service|dmesg|logcat|ip|ifconfig|netstat|ss|ping|\
        wm|cat|head|tail|less|more|echo|wc|grep|awk|sed|sort|uniq|cut|tr)
            return 0 ;;
    esac
    return 1
}

# 首命令必须是已知只读工具（不在白名单的裸命令一律拒绝）。
# 这是第二道门；包装器 adb_ro.sh 仍是最终闸门。
is_readonly_first() {
    [ "$1" = screencap ] && return 0
    is_pipe_safe "$1"
}

validate_cmd() {
    local cmd=$1
    case "$cmd" in
        *';'*|*'&&'*|*'||'*|*'&'*|*'$('*|*'`'*|*'<'*|*'>'*|*$'\n'*)
            printf 'REFUSED (local policy): compound/redirect/placeholder: %s\n' "$cmd" >&2
            return 2
            ;;
    esac

    # 管道右侧只允许只读消费者；命令本身不要用含 | 的正则。
    # 首段单独由 is_readonly_first 校验（screencap 只能作为首命令）。
    local oldifs=$IFS part first idx=0
    IFS='|'
    for part in $cmd; do
        idx=$((idx+1))
        [ "$idx" -eq 1 ] && continue
        part=${part# }
        first=${part%% *}
        if ! is_pipe_safe "$first"; then
            IFS=$oldifs
            printf 'REFUSED (local policy): pipe stage starts with %s: %s\n' "$first" "$cmd" >&2
            return 2
        fi
    done
    IFS=$oldifs

    first=${cmd%% *}
    if ! is_readonly_first "$first"; then
        printf 'REFUSED (local policy): command not in read-only whitelist: %s\n' "$first" >&2
        return 2
    fi
    case "$first" in
        logcat)
            case " $cmd " in
                *' -c '*|*' --clear '*|*' -G '*|*' -f '*|*' -r '*)
                    printf 'REFUSED (local policy): destructive logcat: %s\n' "$cmd" >&2
                    return 2 ;;
            esac ;;
        dumpsys)
            case " $cmd " in
                *' --clear '*|*' --reset '*|*' reset '*|*' -c '*)
                    printf 'REFUSED (local policy): destructive dumpsys: %s\n' "$cmd" >&2
                    return 2 ;;
            esac ;;
        service)
            case "$cmd" in
                "service list"|"service check "*) ;;
                *) printf 'REFUSED (local policy): only service list/check: %s\n' "$cmd" >&2
                   return 2 ;;
            esac ;;
        cmd)
            case "$cmd" in
                "cmd car_service --help"|"cmd car_service get-property-value "*) ;;
                *) printf 'REFUSED (local policy): only read-only car_service cmd: %s\n' "$cmd" >&2
                   return 2 ;;
            esac ;;
        pm)
            case "$cmd" in
                "pm list "*|"pm path "*|"pm dump "*|"pm sig "*) ;;
                *) printf 'REFUSED (local policy): only pm list/path/dump/sig: %s\n' "$cmd" >&2
                   return 2 ;;
            esac ;;
        wm)
            case "$cmd" in
                'wm size'|'wm density') ;;
                *) printf 'REFUSED (local policy): only bare wm size/density: %s\n' "$cmd" >&2
                   return 2 ;;
            esac ;;
        date)
            [ "$cmd" = date ] || { printf 'REFUSED (local policy): date with args: %s\n' "$cmd" >&2; return 2; } ;;
        dmesg)
            case " $cmd " in
                *' -c '*|*' -n '*|*' -D '*|*' -E '*)
                    printf 'REFUSED (local policy): destructive dmesg: %s\n' "$cmd" >&2
                    return 2 ;;
            esac ;;
        sed)
            case " $cmd " in
                *' -i '*|*' -i.bak '*|*' --in-place '*)
                    printf 'REFUSED (local policy): sed in-place: %s\n' "$cmd" >&2
                    return 2 ;;
            esac ;;
        sort)
            case " $cmd " in
                *' -o '*|*' --output '*)
                    printf 'REFUSED (local policy): sort writes file: %s\n' "$cmd" >&2
                    return 2 ;;
            esac ;;
        find)
            case " $cmd " in
                *' -delete '*|*' -exec '*|*' -execdir '*|*' -ok '*|*' -fprint '*|*' -fprintf '*|*' -fls '*)
                    printf 'REFUSED (local policy): find mutates: %s\n' "$cmd" >&2
                    return 2 ;;
            esac ;;
        awk)
            case "$cmd" in
                *'system('*|*'print >'*|*'printf >'*)
                    printf 'REFUSED (local policy): awk may execute/write: %s\n' "$cmd" >&2
                    return 2 ;;
            esac ;;
        ip)
            case "$cmd" in
                'ip addr'|'ip route') ;;
                *) printf 'REFUSED (local policy): only ip addr/route: %s\n' "$cmd" >&2
                   return 2 ;;
            esac ;;
        ifconfig)
            [ "$cmd" = ifconfig ] || { printf 'REFUSED (local policy): ifconfig with args: %s\n' "$cmd" >&2; return 2; } ;;
        top)
            case " $cmd " in
                *' -n '*) ;;
                *) printf 'REFUSED (local policy): top must be bounded with -n: %s\n' "$cmd" >&2
                   return 2 ;;
            esac ;;
        ping)
            case " $cmd " in
                *' -c '*) ;;
                *) printf 'REFUSED (local policy): ping must be bounded with -c: %s\n' "$cmd" >&2
                   return 2 ;;
            esac ;;
        screencap)
            [ "$cmd" = 'screencap -p' ] || { printf 'REFUSED (local policy): only screencap -p to stdout: %s\n' "$cmd" >&2; return 2; } ;;
    esac
    return 0
}

# pull 只允许已知只读路径；拒绝账号/密钥/原始块设备。
validate_remote() {
    local p=$1
    case "$p" in
        /data/system*|/data/misc*|/data/data*|/dev/block*|/proc/kcore|/sys/kernel/debug*)
            printf 'REFUSED (local policy): sensitive pull path: %s\n' "$p" >&2
            return 2 ;;
    esac
    return 0
}

has_area() {
    case " $AREAS " in
        *" $1 "*) return 0 ;;
        *) return 1 ;;
    esac
}

record() {
    # record <id> <area> <command> <file> <rc> <started> <duration_ms> <bytes> <sha> <note>
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$1" "$2" "$3" "$4" "$5" "$6" "$7" "$8" "$9" "${10}" "${11}" >> "$TSV"
}

sha_of() {
    if command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$1" | awk '{print $1}'
    else
        sha256sum "$1" | awk '{print $1}'
    fi
}

fmt_epoch() {
    # 兼容 BSD date（macOS）与 GNU date
    if date -r "$1" +%Y-%m-%dT%H:%M:%S%z >/dev/null 2>&1; then
        date -r "$1" +%Y-%m-%dT%H:%M:%S%z
    else
        date -d "@$1" +%Y-%m-%dT%H:%M:%S%z
    fi
}

# run_shell <id> <area> <device-command> <output-file> [note]
run_shell() {
    local id=$1 area=$2 cmd=$3 out=$4 note=${5:-}
    local file="$RUN/$area/$out"
    if ! validate_cmd "$cmd"; then
        if [ "$MODE" = execute ]; then
            mkdir -p "$RUN/$area"
            record "$id" "$area" "$cmd" "-" "2" \
                "$(date +%Y-%m-%dT%H:%M:%S%z)" "0" "0" "-" "$SERIAL" \
                "refused-by-local-policy"
        fi
        return 2
    fi
    if [ "$MODE" = dry-run ]; then
        printf '[dry-run] %s  %s shell %q  > %s\n' "$id" "$RO" "$cmd" "$file"
        return 0
    fi
    mkdir -p "$RUN/$area"
    local t0 t1 rc bytes sha
    t0=$(date +%s)
    "$RO" shell "$cmd" > "$file" 2>&1
    rc=$?
    t1=$(date +%s)
    bytes=$(wc -c < "$file" | tr -d ' ')
    sha=$(sha_of "$file")
    case "$rc" in
        0) [ -n "$note" ] || note="-" ;;
        1) [ -n "$note" ] || note="no-match-or-error" ;;
        2) note="refused-by-policy" ;;
        *) [ -n "$note" ] || note="adb-error" ;;
    esac
    record "$id" "$area" "$cmd" "$area/$out" "$rc" \
        "$(fmt_epoch "$t0")" \
        "$(( (t1 - t0) * 1000 ))" "$bytes" "$sha" "$SERIAL" "$note"
    printf '  %-4s rc=%-3s %8s B  %s\n' "$id" "$rc" "$bytes" "$out"
}

# run_execout <id> <area> <device-command> <output-file> [note]
run_execout() {
    local id=$1 area=$2 cmd=$3 out=$4 note=${5:-}
    local file="$RUN/$area/$out"
    local err="$file.err"
    if ! validate_cmd "$cmd"; then
        if [ "$MODE" = execute ]; then
            mkdir -p "$RUN/$area"
            record "$id" "$area" "$cmd" "-" "2" \
                "$(date +%Y-%m-%dT%H:%M:%S%z)" "0" "0" "-" "$SERIAL" \
                "refused-by-local-policy"
        fi
        return 2
    fi
    if [ "$MODE" = dry-run ]; then
        printf '[dry-run] %s  %s exec-out %q  > %s\n' "$id" "$RO" "$cmd" "$file"
        return 0
    fi
    mkdir -p "$RUN/$area"
    local t0 t1 rc bytes sha
    t0=$(date +%s)
    "$RO" exec-out "$cmd" > "$file" 2> "$err"
    rc=$?
    t1=$(date +%s)
    bytes=$(wc -c < "$file" | tr -d ' ')
    sha=$(sha_of "$file")
    case "$rc" in
        0)
            if [ "${out##*.}" = png ]; then
                if [ "$(head -c 8 "$file" | od -An -tx1 | tr -d ' \n')" != "89504e470d0a1a0a" ]; then
                    note="bad-png-header"
                fi
            fi
            [ -n "$note" ] || note="-" ;;
        2) note="refused-by-policy" ;;
        *) [ -n "$note" ] || note="exec-out-error" ;;
    esac
    record "$id" "$area" "$cmd" "$area/$out" "$rc" \
        "$(fmt_epoch "$t0")" \
        "$(( (t1 - t0) * 1000 ))" "$bytes" "$sha" "$SERIAL" "$note"
    printf '  %-4s rc=%-3s %8s B  %s\n' "$id" "$rc" "$bytes" "$out"
}

# pull_path <id> <area> <remote> <local-relative> [note]
pull_path() {
    local id=$1 area=$2 remote=$3 local=$4 note=${5:-}
    local dest="$RUN/$area/$local"
    if ! validate_remote "$remote"; then
        if [ "$MODE" = execute ]; then
            record "$id" "$area" "$remote" "-" "2" \
                "$(date +%Y-%m-%dT%H:%M:%S%z)" "0" "0" "-" "$SERIAL" \
                "refused-by-local-policy"
        fi
        return 2
    fi
    if [ "$MODE" = dry-run ]; then
        printf '[dry-run] %s  %s pull %s %s\n' "$id" "$RO" "$remote" "$dest"
        return 0
    fi
    mkdir -p "$(dirname "$dest")"
    local t0 t1 rc bytes sha
    t0=$(date +%s)
    "$RO" pull "$remote" "$dest" > /dev/null 2>&1
    rc=$?
    t1=$(date +%s)
    if [ -f "$dest" ]; then
        bytes=$(wc -c < "$dest" | tr -d ' ')
        sha=$(sha_of "$dest")
    elif [ -d "$dest" ]; then
        bytes=$(du -sk "$dest" | awk '{print $1 * 1024}')
        sha="-"
    else
        bytes=0
        sha="-"
    fi
    [ "$rc" -eq 0 ] || note="pull-error"
    record "$id" "$area" "$remote" "$area/$local" "$rc" \
        "$(fmt_epoch "$t0")" \
        "$(( (t1 - t0) * 1000 ))" "$bytes" "$sha" "$SERIAL" "${note:--}"
    printf '  %-4s rc=%-3s %8s B  %s\n' "$id" "$rc" "$bytes" "$local"
}

record_skip() {
    # record_skip <id> <area> <reason>
    local id=$1 area=$2 reason=$3
    if [ "$MODE" = dry-run ]; then
        printf '[dry-run] %s  SKIP: %s\n' "$id" "$reason"
        return 0
    fi
    record "$id" "$area" "-" "-" "0" "$(date +%Y-%m-%dT%H:%M:%S%z)" "0" "0" "-" "$SERIAL" "skipped: $reason"
    printf '  %-4s SKIP  %s\n' "$id" "$reason"
}

# ---------------------------------------------------------------- 采集组

area_A() {
    log "== A 身份与构建 =="
    run_shell A02 A-identity "getprop" A02-getprop-all.txt
    run_shell A03 A-identity "uname -a" A03-uname.txt
    run_shell A04 A-identity "cat /proc/version" A04-proc-version.txt
    run_shell A05 A-identity "cat /proc/cmdline" A05-cmdline.txt
    run_shell A06 A-identity "id" A06-id.txt
    run_shell A07 A-identity "whoami" A07-whoami.txt
    run_shell A08 A-identity "cat /sys/fs/selinux/enforce" A08-selinux-enforce.txt
    run_shell A09 A-identity "ls -l /system/bin/su /system/xbin/su /sbin/su" A09-su-binaries.txt
    run_shell A10a A-identity "getprop ro.debuggable" A10a-ro-debuggable.txt
    run_shell A10b A-identity "getprop ro.secure" A10b-ro-secure.txt
    run_shell A10c A-identity "getprop ro.build.type" A10c-ro-build-type.txt
    run_shell A10d A-identity "getprop ro.build.tags" A10d-ro-build-tags.txt
    run_shell A11 A-identity "getprop | grep -Ei -e adb -e wifiadb" A11-adb-props.txt
}

area_B() {
    log "== B 硬件与外设 =="
    run_shell B01 B-hardware "cat /proc/cpuinfo" B01-cpuinfo.txt
    run_shell B02 B-hardware "cat /proc/meminfo" B02-meminfo.txt
    run_shell B03 B-hardware "df -h" B03-df.txt
    run_shell B04 B-hardware "ls -l /dev/block/by-name" B04-by-name.txt
    run_shell B05 B-hardware "cat /proc/partitions" B05-partitions.txt
    run_shell B06 B-hardware "ls -l /dev/cis_can_mpu /dev/cis_mcu_mpu /dev/cis_rpc_node /dev/ttyS1 /dev/ttyC0 /dev/spidev32764.0" B06-dev-nodes.txt
    run_shell B07 B-hardware "ls -l /sys/class/misc/cis_mcu_mpu/" B07-cis-sysfs.txt
    run_shell B08 B-hardware "cat /sys/class/misc/cis_mcu_mpu/sw_version" B08-mcu-sw-version.txt
    run_shell B09 B-hardware "wm size" B09-wm-size.txt
    run_shell B10 B-hardware "wm density" B10-wm-density.txt
    run_shell B11 B-hardware "dumpsys display" B11-display.txt
    # screencap 默认不执行：包装器当前白名单没有 screencap（见计划 §1.3）。
    # 用户确认已把 screencap 加入包装器白名单后，再显式传 --with-screenshot。
    if [ "$SCREENSHOT" -eq 1 ]; then
        run_execout B12 B-hardware "screencap -p" B12-screen.png
    else
        record_skip B12 B-hardware "screencap disabled (use --with-screenshot after patching wrapper)"
    fi
    run_shell B13 B-hardware "cat /proc/device-tree/model" B13-dt-model.txt
    run_shell B14 B-hardware "ls -la /dev" B14-dev-list.txt
    run_shell B15 B-hardware "ls -la /sys/bus/usb/devices" B15-usb-devices.txt
    run_shell B16 B-hardware "dumpsys usb" B16-usb-dump.txt
}

area_C() {
    log "== C 进程与服务 =="
    run_shell C01 C-processes "ps -A" C01-ps.txt
    run_shell C02 C-processes "dumpsys activity services" C02-activity-services.txt
    run_shell C03 C-processes "service list" C03-service-list.txt
    run_shell C04 C-processes "getprop | grep init.svc" C04-init-svc.txt
    run_shell C05 C-processes "lshal" C05-lshal.txt
}

area_D() {
    log "== D 车辆信号（VHAL） =="
    run_shell D01 D-vehicle "lshal | grep -i vehicle" D01-vhal.txt
    run_shell D02 D-vehicle "dumpsys car_service" D02-car-service.txt
    run_shell D03 D-vehicle "dumpsys car_service --help" D03-car-help.txt
    run_shell D04 D-vehicle "cmd car_service --help" D04-cmd-help.txt
    run_shell D05 D-vehicle "dumpsys package com.android.car" D05-car-package.txt
    run_shell D06 D-vehicle "dumpsys activity services com.android.car" D06-car-services.txt
    run_shell D09 D-vehicle "dumpsys car_service --all" D09-car-all.txt
    # D07 从 A02 本地过滤；D08 需要先看 D04 的 help，
    # 确认存在 get-property-value 后再手工执行；脚本不猜属性 ID，也不执行任何 set-*。
    record_skip D08 D-vehicle "manual: only after D04 shows get-property-value"
}

area_E() {
    log "== E 应用层 =="
    run_shell E01 E-apps "pm list packages -f" packages.txt
    run_shell E02 E-apps "pm list packages -f | wc -l" package-count.txt
    run_shell E02b E-apps "find /system/app /system/priv-app /vendor/overlay /vendor/theme -name '*.apk' | wc -l" apk-file-count.txt
    run_shell E03 E-apps "pm list packages -f | grep -E -e sgmw -e pateo -e carota -e fota" key-packages.txt
    run_shell E06 E-apps "du -sh /system/priv-app /system/app /vendor/theme /vendor/overlay /data/app" du.txt
    run_shell E07 E-apps "ls -l /data/app" data-app.txt
    run_shell E08-list E-apps "find /system/app /system/priv-app /vendor/overlay /vendor/theme -name '*.apk'" apk-paths.txt
    # 关键包详情与路径：逐包执行，避免一条命令里堆太多输出
    local pkg
    for pkg in com.sgmw.lingos.fota com.carota.sgmw \
               com.android.car.systemupdater com.android.car \
               com.sgmw.carstate.service com.sgmw.lingos.launcher; do
        run_shell "E04-$pkg" E-apps "dumpsys package $pkg" "pkg-$pkg.txt"
        run_shell "E05-$pkg" E-apps "pm path $pkg" "path-$pkg.txt"
    done
    if [ "$PULL_APKS" -eq 1 ]; then
        pull_apks
    else
        record_skip E08 E-apps "APK bulk pull disabled (use --pull-apks)"
    fi
}

pull_apks() {
    [ "$MODE" = dry-run ] && { log "[dry-run] E08  pull APKs listed in $RUN/E-apps/apk-paths.txt"; return 0; }
    local list="$RUN/E-apps/apk-paths.txt"
    [ -f "$list" ] || { record_skip E08 E-apps "apk-paths.txt missing"; return 0; }
    local avail_kb
    avail_kb=$(df -k . | awk 'NR==2 {print $4}')
    if [ "${avail_kb:-0}" -lt 5242880 ]; then
        record_skip E08 E-apps "local disk < 5 GiB (${avail_kb} KiB)"
        return 0
    fi
    local path rel dest
    while IFS= read -r path; do
        [ -n "$path" ] || continue
        case "$path" in
            /system/*|/vendor/*|/product/*|/odm/*|/data/app/*) ;;
            *) record_skip E08 E-apps "path not allowed: $path"; continue ;;
        esac
        rel=${path#/}
        dest="apk/$rel"
        if [ -f "$RUN/E-apps/$dest" ]; then
            record_skip "E08-$rel" E-apps "already pulled: $path"
            continue
        fi
        pull_path "E08-$rel" E-apps "$path" "$dest" "path=$path"
    done < "$list"
}

area_F() {
    log "== F OTA 链路 =="
    run_shell F02 F-ota "dumpsys package com.sgmw.lingos.fota" F02-fota-package.txt
    run_shell F03 F-ota "dumpsys package com.carota.sgmw" F03-carota-package.txt
    run_shell F04 F-ota "dumpsys package com.android.car.systemupdater" F04-systemupdater-package.txt
    run_shell F06 F-ota "ls -la /otadata" F06-otadata.txt
    run_shell F07 F-ota "find /otadata -maxdepth 3 -type f" F07-otadata-files.txt
    run_shell F08 F-ota "ls -la /data/data/com.sgmw.lingos.fota" F08-fota-data.txt
    run_shell F08b F-ota "find /data -maxdepth 4 -type f -name '*update*'" F08b-data-update.txt
    run_shell F08c F-ota "find /data -maxdepth 4 -type f -name '*.zip'" F08c-data-zip.txt
    run_shell F08d F-ota "find /data -maxdepth 4 -type f -name 'payload.bin'" F08d-data-payload.txt
    run_shell F09-recovery F-ota "ls -la /cache/recovery" F09-cache-recovery.txt
    run_shell F09-mcu F-ota "cat /cache/recovery/mcu.log" F09-mcu-log.txt
    run_shell F10 F-ota "getprop ro.boot.slot_suffix" F10-slot.txt
    run_shell F15 F-ota "ls -l /system/bin/upgrade_mcu /system/bin/upgrade_lcd /system/bin/update_mcu.sh /system/bin/update_lcd.sh" F15-upgrade-files.txt
    pull_path F16 F-ota "/system/bin/update_mcu.sh" "update_mcu.sh"
    pull_path F17 F-ota "/system/bin/update_lcd.sh" "update_lcd.sh"
    run_shell F20a F-ota "getprop init.svc.update_engine" F20-update-engine-svc.txt
    run_shell F20b F-ota "ls -l /system/bin/update_engine" F20-update-engine-bin.txt
    run_shell F20c F-ota "logcat -d -s update_engine" F20-update-engine-log.txt
    run_shell F21 F-ota "logcat -d -s Fota" F21-fota-tag.txt
    # F18/F19 需要先看 F07 的实际结果再按路径 pull；脚本不猜路径。
    record_skip F18 F-ota "manual: pull update_config.txt found by F07"
    record_skip F19 F-ota "manual: pull instrument.zip/display_update.bin found by F07"
}

area_G() {
    log "== G 运行时日志 =="
    run_shell G01 G-logs "logcat -d -b all -v threadtime" G01-logcat-all.txt
    run_shell G02 G-logs "logcat -d -b crash -v threadtime" G02-logcat-crash.txt
    run_shell G03 G-logs "logcat -d -b events -v threadtime" G03-logcat-events.txt
    run_shell G04 G-logs "dmesg" G04-dmesg.txt
    run_shell G05 G-logs "dumpsys dropbox --print system_app_anr" G05-anr.txt
    run_shell G06 G-logs "dumpsys dropbox --print system_app_crash" G06-crash.txt
    run_shell G07 G-logs "dumpsys dropbox --print SYSTEM_TOMBSTONE" G07-tombstone.txt
    run_shell G08 G-logs "ls -la /data/anr /data/tombstones" G08-anr-tombstones.txt
    run_shell G09 G-logs "cat /proc/uptime" G09-uptime.txt
}

area_H() {
    log "== H 文件系统快照 =="
    run_shell H01 H-fs "ls -la /" H01-root.txt
    run_shell H02 H-fs "ls -l /FWUpgradeInit.rc" H02-fwupgrade.txt
    run_shell H03 H-fs "cat /FWUpgradeInit.rc" H03-fwupgrade-content.txt
    run_shell H04 H-fs "cat /proc/mounts" H04-mounts.txt
    pull_path H05 H-fs "/vendor/etc/init" "vendor-etc-init"
    pull_path H06 H-fs "/system/etc/init" "system-etc-init"
    pull_path H07 H-fs "/vendor/build.prop" "vendor-build.prop"
    pull_path H08 H-fs "/system/build.prop" "system-build.prop"
    pull_path H09 H-fs "/default.prop" "default.prop"
    pull_path H10 H-fs "/vendor/manifest.xml" "vendor-manifest.xml"
    pull_path H11 H-fs "/vendor/odm/etc/vintf" "vintf"
    run_shell H12 H-fs "ls -la /vendor/firmware" H12-firmware.txt
    run_shell H13 H-fs "ls -la /vendor" H13-vendor-root.txt
    run_shell H14 H-fs "ls -la /system" H14-system-root.txt
    run_shell H15 H-fs "ls -la /otadata /vrdata" H15-data-mounts.txt
    run_shell H16 H-fs "find /vendor /system -maxdepth 3 -type d" H16-tree-dirs.txt
    run_shell H17 H-fs "find /system /vendor -maxdepth 5 -type f -name bin2xml -o -type f -name xml_to_bin" H17-awtk-tools.txt
}

area_I() {
    log "== I 网络 =="
    run_shell I01 I-network "ip addr" I01-ip-addr.txt
    run_shell I02 I-network "ip route" I02-ip-route.txt
    run_shell I03 I-network "ss -lntu" I03-listen.txt
    run_shell I04 I-network "cat /proc/net/arp" I04-arp.txt
    # I06 ping 只作为连接排查的可选项，默认不执行。
    record_skip I06 I-network "ping disabled by default"
}

area_J() {
    log "== J 性能基线 =="
    run_shell J01 J-perf "dumpsys meminfo" J01-meminfo.txt
    run_shell J02 J-perf "dumpsys cpuinfo" J02-cpuinfo.txt
    run_shell J03 J-perf "dumpsys procstats --hours 3" J03-procstats.txt
    run_shell J04 J-perf "dumpsys gfxinfo com.sgmw.lingos.launcher" J04-gfxinfo.txt
    run_shell J05 J-perf "dumpsys batterystats" J05-batterystats.txt
    run_shell J06 J-perf "top -b -n 1" J06-top.txt
}

# 本地派生文件：不发任何设备命令，只对已抓到的全量 dump 做过滤。
derive_one() {
    # derive_one <id> <area> <src> <pattern> <out> [note]
    local id=$1 area=$2 src=$3 pattern=$4 out=$5 note=${6:-}
    local file="$RUN/$area/$out"
    if [ ! -f "$src" ]; then
        record_skip "$id" "$area" "source missing: $src"
        return 0
    fi
    grep -Ei -- "$pattern" "$src" > "$file"
    local rc=$?
    [ "$rc" -eq 1 ] && note="no-match"
    record "$id" "$area" "local:grep -Ei '$pattern' $src" "$area/$out" "$rc" \
        "$(date +%Y-%m-%dT%H:%M:%S%z)" "0" \
        "$(wc -c < "$file" | tr -d ' ')" "$(sha_of "$file")" "$SERIAL" \
        "${note:--}"
    printf '  %-4s local %s\n' "$id" "$out"
}

derive_outputs() {
    if [ "$MODE" = dry-run ]; then
        log "[dry-run] [[local]] grep 派生：C06 D07 F01 F05 F11 F12 F13 F14 I05 J07（不连设备）"
        log "[dry-run] [[local]] E09 APK sha256 清单（仅 --pull-apks 后生成）"
        return 0
    fi
    local A02="$RUN/A-identity/A02-getprop-all.txt"
    local C01="$RUN/C-processes/C01-ps.txt"
    local D02="$RUN/D-vehicle/D02-car-service.txt"
    local G01="$RUN/G-logs/G01-logcat-all.txt"
    local G03="$RUN/G-logs/G03-logcat-events.txt"
    local G04="$RUN/G-logs/G04-dmesg.txt"

    derive_one C06 C-processes "$C01" \
        'fota|carota|update_engine|systemupdater|vehicle|car_service|mcu|can|avm|instrument' \
        C06-filtered-ps.txt
    derive_one D07 D-vehicle "$A02" 'car|vehicle|can' D07-vehicle-props.txt
    derive_one F01 F-ota "$C01" 'fota|carota|update_engine|systemupdater' F01-ps.txt
    derive_one F05 F-ota "$A02" 'ota|update|mcu|display|instrument|version' F05-ota-props.txt
    derive_one F11 F-ota "$G04" 'ttyS1|mcu|can' F11-dmesg-filtered.txt
    derive_one F12 F-ota "$A02" 'instrument|meter|cluster|display' F12-instrument-props.txt
    derive_one F13 F-ota "$D02" 'instrument|meter|cluster|upgrade' F13-car-instrument.txt
    derive_one F14 F-ota "$G01" \
        'fota|carota|update_engine|systemupdater|instrument|ICSystem|ICsystem|timeNeeded|TimeNeeded|upgrade|meter|mcu' \
        F14-ota-log.txt
    derive_one I05 I-network "$A02" 'wifi|dhcp|net\.' I05-net-props.txt
    derive_one J07 J-perf "$G03" 'boot_progress|boot_completed|sf_stop_bootanim' J07-boot-events.txt

    # E09：本地 APK 校验清单（不解析签名，只做 sha256）。
    if [ -d "$RUN/E-apps/apk" ]; then
        find "$RUN/E-apps/apk" -type f -name '*.apk' -print0 \
            | xargs -0 shasum -a 256 > "$RUN/E-apps/apk-sha256.txt"
        record E09 E-apps "local:shasum -a 256 apk/*" "E-apps/apk-sha256.txt" "0" \
            "$(date +%Y-%m-%dT%H:%M:%S%z)" "0" \
            "$(wc -c < "$RUN/E-apps/apk-sha256.txt" | tr -d ' ')" \
            "$(sha_of "$RUN/E-apps/apk-sha256.txt")" "$SERIAL" "-"
    fi
}

# ---------------------------------------------------------------- 主流程

preflight() {
    if [ ! -x "$RO" ]; then
        echo "ERROR: wrapper not executable: $RO" >&2
        exit 1
    fi
    if [ "$MODE" = dry-run ]; then
        log "[dry-run] wrapper: $RO"
        log "[dry-run] run dir: $RUN"
        log "[dry-run] areas:   $AREAS"
        return 0
    fi
    mkdir -p "$RUN"/00-meta "$RUN"/A-identity "$RUN"/B-hardware \
             "$RUN"/C-processes "$RUN"/D-vehicle "$RUN"/E-apps/apk \
             "$RUN"/F-ota "$RUN"/G-logs "$RUN"/H-fs "$RUN"/I-network "$RUN"/J-perf
    printf 'id\tarea\tcommand\tfile\trc\tstarted_at\tduration_ms\tbytes\tsha256\tserial\tnote\n' > "$TSV"

    # 本地磁盘门槛：全量含 APK 至少 5 GiB，其余至少 1 GiB。
    local need_kb=1048576 avail_kb
    [ "$PULL_APKS" -eq 1 ] && need_kb=5242880
    avail_kb=$(df -k . | awk 'NR==2 {print $4}')
    if [ "${avail_kb:-0}" -lt "$need_kb" ]; then
        echo "ERROR: local disk free ${avail_kb} KiB < required ${need_kb} KiB" >&2
        exit 1
    fi

    local rc
    "$RO" devices > "$RUN/00-meta/devices.txt" 2>&1
    rc=$?
    record A01 00-meta "devices" "00-meta/devices.txt" "$rc" \
        "$(date +%Y-%m-%dT%H:%M:%S%z)" "0" \
        "$(wc -c < "$RUN/00-meta/devices.txt" | tr -d ' ')" \
        "$(sha_of "$RUN/00-meta/devices.txt")" "${SERIAL:--}" \
        "$([ "$rc" -eq 0 ] && echo ok || echo devices-error)"

    local ndev
    ndev=$(awk 'NR>1 && $2=="device" {n++} END{print n+0}' "$RUN/00-meta/devices.txt")
    if [ -z "$SERIAL" ]; then
        [ "$ndev" -eq 1 ] || {
            echo "ERROR: ${ndev} authorized devices; set ANDROID_SERIAL explicitly." >&2
            echo "       See docs/ADB-COLLECTION-PLAN.md §2." >&2
            exit 1
        }
        SERIAL=$(awk 'NR>1 && $2=="device" {print $1; exit}' "$RUN/00-meta/devices.txt")
    fi
    if [ -z "$SERIAL" ]; then
        echo "ERROR: no authorized device. Check USB / Wi-Fi ADB first." >&2
        echo "       See docs/ADB-COLLECTION-PLAN.md §2." >&2
        exit 1
    fi
    export ANDROID_SERIAL="$SERIAL"

    {
        echo "# host metadata"
        echo "date: $(date +%Y-%m-%dT%H:%M:%S%z)"
        echo "host: $(uname -a)"
        echo "disk_free: $(df -h . | awk 'NR==2 {print $4}')"
        echo "wrapper: $RO"
        echo "wrapper_sha256: $(sha_of "$RO")"
        echo "serial: $SERIAL"
        echo "authorized_devices: $ndev"
        echo "areas: $AREAS"
        echo "pull_apks: $PULL_APKS"
        echo "adb_version: $(command -v adb >/dev/null 2>&1 && adb version 2>/dev/null | head -1 || echo unknown)"
    } > "$RUN/00-meta/host.txt"

    # 采集前后快照：属性用于证明未改属性，ps/df 用于解释正常波动。
    STARTED_AT=$(date +%Y-%m-%dT%H:%M:%S%z)
    run_shell M02 00-meta "getprop" "getprop-before.txt"
    run_shell M04 00-meta "ps -A" "ps-before.txt"
    run_shell M05 00-meta "df -h" "df-before.txt"
    run_shell A00 00-meta "getprop ro.serialno" "ro-serialno.txt"
    local ro_serial
    ro_serial=$(tr -d '\r\n' < "$RUN/00-meta/ro-serialno.txt" 2>/dev/null || true)
    if [ -n "$ro_serial" ] && [ "$ro_serial" != "$SERIAL" ]; then
        case "$SERIAL" in
            *:*)
                # TCP 传输时 devices 显示的是 IP:port，与硬件序列号本就不同。
                log "note: TCP transport $SERIAL, hardware ro.serialno=$ro_serial"
                echo "hardware_serial: $ro_serial" >> "$RUN/00-meta/host.txt" ;;
            *)
                echo "ERROR: devices serial=$SERIAL but ro.serialno=$ro_serial" >&2
                exit 1 ;;
        esac
    fi
    log "采集开始：$STARTED_AT  serial=$SERIAL"
}

postflight() {
    [ "$MODE" = dry-run ] && return 0
    run_shell M03 00-meta "getprop" "getprop-after.txt"
    run_shell M06 00-meta "ps -A" "ps-after.txt"
    run_shell M07 00-meta "df -h" "df-after.txt"
    diff -u "$RUN/00-meta/getprop-before.txt" "$RUN/00-meta/getprop-after.txt" \
        > "$RUN/00-meta/getprop.diff" 2>&1 || true
    diff -u "$RUN/00-meta/ps-before.txt" "$RUN/00-meta/ps-after.txt" \
        > "$RUN/00-meta/ps.diff" 2>&1 || true
    diff -u "$RUN/00-meta/df-before.txt" "$RUN/00-meta/df-after.txt" \
        > "$RUN/00-meta/df.diff" 2>&1 || true
    ENDED_AT=$(date +%Y-%m-%dT%H:%M:%S%z)
    {
        echo "# 只读声明"
        echo
        echo "- 本脚本所有设备命令均经 \`$RO\` 发出。"
        echo "- 未执行 setprop / settings put / pm install / am start /"
        echo "  rm / dd / mount -o rw / logcat -c / reboot / su。"
        echo "- 命令原文与退出码见 \`index.tsv\`，可逐条审计。"
        echo "- 采集窗口：$STARTED_AT — $ENDED_AT"
        echo "- 属性/进程/磁盘快照差异见 \`*.diff\`（系统自身变化也会出现）。"
        echo "- 例外：若用户选择 Wi-Fi ADB，\`adb connect\` 是主机侧动作，"
        echo "  不在本脚本内，也不改变设备状态；见计划 §2.3。"
        if [ -f "$RUN/00-meta/user-authorized-change.md" ]; then
            echo "- 用户授权变更：见 00-meta/user-authorized-change.md"
            echo "  （唯一一次 setprop，由用户本人执行；不计入本脚本命令）"
        else
            echo "- 本次没有任何状态修改，包括 setprop/settings。"
        fi
    } > "$RUN/00-meta/readonly-proof.md"
    write_manifest
    find "$RUN" -type f ! -name checksums.sha256 -print0 \
        | xargs -0 shasum -a 256 > "$RUN/checksums.sha256"
    log "采集结束：$ENDED_AT"
    log "输出：$RUN"
}

write_manifest() {
    local total ok refused failed skipped nmatch
    total=$(awk 'NR>1 {n++} END{print n+0}' "$TSV")
    ok=$(awk -F'\t' 'NR>1 && $5=="0" && $11 !~ /^skipped/ {n++} END{print n+0}' "$TSV")
    refused=$(awk -F'\t' 'NR>1 && $5=="2" {n++} END{print n+0}' "$TSV")
    skipped=$(awk -F'\t' 'NR>1 && $11 ~ /^skipped/ {n++} END{print n+0}' "$TSV")
    nmatch=$(awk -F'\t' 'NR>1 && $5=="1" {n++} END{print n+0}' "$TSV")
    failed=$(awk -F'\t' 'NR>1 && $5!="0" && $5!="1" && $5!="2" {n++} END{print n+0}' "$TSV")
    {
        echo "# ADB 采集 MANIFEST — $(basename "$RUN")"
        echo
        echo "- 采集时间：$STARTED_AT — $ENDED_AT"
        echo "- 设备序列号：$SERIAL"
        echo "- 构建指纹：见 A-identity/A02-getprop-all.txt 的 ro.build.fingerprint"
        echo "- 连接方式：USB / Wi-Fi 5557（由用户确认）"
        echo "- 包装器：$RO（sha256: $(sha_of "$RO")）"
        echo "- 命令总数：$total；成功：$ok；无匹配：$nmatch；拒绝：$refused；失败：$failed；跳过：$skipped"
        echo "- 只读声明：见 00-meta/readonly-proof.md"
        echo
        echo "## 分组计数"
        echo
        echo "| 组 | 条数 |"
        echo "|---|---:|"
        awk -F'\t' 'NR>1 {c[$2]++} END {for (k in c) print "| " k " | " c[k] " |"}' "$TSV" | sort
        echo
        echo "## 跳过/拒绝明细"
        echo
        awk -F'\t' 'NR>1 && ($5=="2" || $11 ~ /^skipped/) {print "- " $1 "：" ($11==""?"refused":$11)}' "$TSV"
        echo
        echo "## 关键发现（采集后人工填写）"
        echo
        echo "- U-18："
        echo "- U-16："
        echo "- U-09/U-17："
    } > "$RUN/MANIFEST.md"
}

# 本地自检：不连设备，只验证第二道门（validate_cmd / validate_remote）。
# 用法：scripts/collect_adb.sh --self-test
self_test() {
    local fail=0 nbad=0 ngood=0 c
    local -a must_refuse=(
        "setprop sys.wifiadb.enable true"
        "settings put global adb_enabled 1"
        "logcat -c"
        "logcat -b main -c"
        "logcat --clear"
        "logcat -G 2M"
        "logcat -f /sdcard/x.log"
        "dumpsys batterystats --reset"
        "dumpsys dropbox --clear"
        "service call phone 1"
        "cmd car_service set-property-value 1234 5678 1"
        "pm install /data/local/tmp/x.apk"
        "pm clear com.sgmw.lingos.fota"
        "screencap /sdcard/x.png"
        "getprop ; setprop sys.wifiadb.enable true"
        "getprop && reboot"
        "ls /data | tee /sdcard/x"
        "ls /data > /sdcard/x"
        "sed -i s/a/b/ /system/build.prop"
        "sort -o /sdcard/x /sdcard/y"
        "find / -delete"
        "find / -name x -exec rm {} ;"
        "awk 'BEGIN{system(\"reboot\")}'"
        "ip link set wlan0 down"
        "wm size 1080x1920"
        "top -d 1"
        "ping 8.8.8.8"
        "dmesg -c"
        "date +%s"
        "rm -rf /data/local/tmp/x"
        "reboot"
    )
    local -a must_allow=(
        "getprop"
        "getprop ro.serialno"
        "getprop | grep -Ei -e adb -e wifiadb"
        "ls -la /dev"
        "dumpsys car_service --all"
        "service list"
        "cmd car_service --help"
        "cmd car_service get-property-value 0x1234 0x5678"
        "pm list packages -f"
        "wm size"
        "ip addr"
        "ip route"
        "ifconfig"
        "top -n 1 -b"
        "ping -c 1 127.0.0.1"
        "screencap -p"
        "dmesg | head -50"
        "logcat -d -b all -v threadtime"
        "df -k"
        "cat /proc/cpuinfo"
        "date"
        "find /vendor -maxdepth 3 -name '*.rc'"
    )
    local -a paths_refuse=(
        "/data/system/users/0/settings_global.xml"
        "/data/misc/wifi/WifiConfigStore.xml"
        "/data/data/com.sgmw/databases/x.db"
        "/dev/block/by-name/boot"
        "/proc/kcore"
        "/sys/kernel/debug/tracing"
    )
    local -a paths_allow=(
        "/otadata/update_config.txt"
        "/vendor/build.prop"
        "/sys/class/net/wlan0/address"
        "/data/vendor/logs/x.log"
        "/data/local/tmp/x.apk"
    )

    for c in "${must_refuse[@]}"; do
        if validate_cmd "$c" 2>/dev/null; then
            printf 'SELF-TEST FAIL: 应拒绝却通过: %s\n' "$c"
            fail=$((fail+1))
        fi
        nbad=$((nbad+1))
    done
    for c in "${must_allow[@]}"; do
        if ! validate_cmd "$c" 2>/dev/null; then
            printf 'SELF-TEST FAIL: 应通过却被拒: %s\n' "$c"
            fail=$((fail+1))
        fi
        ngood=$((ngood+1))
    done
    for c in "${paths_refuse[@]}"; do
        if validate_remote "$c" 2>/dev/null; then
            printf 'SELF-TEST FAIL: 应拒绝却通过(pull): %s\n' "$c"
            fail=$((fail+1))
        fi
        nbad=$((nbad+1))
    done
    for c in "${paths_allow[@]}"; do
        if ! validate_remote "$c" 2>/dev/null; then
            printf 'SELF-TEST FAIL: 应通过却被拒(pull): %s\n' "$c"
            fail=$((fail+1))
        fi
        ngood=$((ngood+1))
    done

    if [ "$fail" -eq 0 ]; then
        printf 'self-test: PASS（拒绝用例 %d，放行用例 %d）\n' "$nbad" "$ngood"
        return 0
    fi
    printf 'self-test: FAIL（%d 个用例不符）\n' "$fail"
    return 1
}

if [ "$SELF_TEST" = 1 ]; then
    self_test
    exit $?
fi

preflight
log "mode=$MODE  RO=$RO  RUN=$RUN"

has_area A && area_A
has_area B && area_B
has_area C && area_C
has_area D && area_D
has_area E && area_E
has_area F && area_F
has_area G && area_G
has_area H && area_H
has_area I && area_I
has_area J && area_J

derive_outputs

postflight
