# 车机 ADB 只读数据采集计划

> 状态：**仅规划，尚未连接任何设备**。
> 适用对象：SGMW F410S 车机（MT8666P / Android 9，userdebug）。
> 依据：`PLAN.md`、`docs/ARCHITECTURE.md`、`docs/SERVICES.md`、
> `docs/APPS.md`、`docs/FILESYSTEM.md`、`docs/OTA-FLOW.md`、
> `docs/UNKNOWNS.md`（U-01…U-18），以及
> `~/.codewhale/scripts/car/adb_ro.sh` 的实际源码。
> 日期：2026-10-31。

## 0. 摘要

本计划把"能通过 ADB 看到的 Android 侧证据"分成 A–J 十组，
每条命令都经 `adb_ro.sh` 发出，输出落到 `collected/<RUN>/`。
最高价值的三组是：

- **F. OTA 链路**：直接冲击 U-16（仪表包如何到达仪表）、U-17（三套 OTA 分工）、
  U-09（车端解析哪些字段）；
- **H. 文件系统快照**：只能确认当前运行根下 `/FWUpgradeInit.rc` 是否存在；
  若不存在，U-18 仍未解（可能在 ramdisk/首次启动时生成），见 §6.2；
- **D. 车辆信号**：拿到 VHAL 服务、可能的属性列表与当前值；若 dump 不含值，
  按 D03/D04 的 help 决定是否可读，不猜 ID。

同时必须诚实：ADB **到不了仪表（AMT630HV100 / FreeRTOS），也到不了整车 MCU
（S32K）**，因此 U-01…U-08、U-10、U-11、U-13 这类固件内部问题，
ADB 采集基本无解；U-16 也只能拿到"车机侧看到了什么"，拿不到仪表侧串口。

---

## 1. 第一硬约束：只读，绝不修改车机

### 1.1 规则

用户原话：**「规定只能采集不允许修改车机任何数据」**。

因此：

1. 所有对设备的命令必须经 `~/.codewhale/scripts/car/adb_ro.sh` 发出；
2. 不执行任何 `setprop` / `settings put` / `pm install` / `am start` /
   `rm` / `dd` / `mount -o rw` / `logcat -c` / `reboot` / `su -c`；
3. 不执行 `adb root`、`adb remount`、`adb reboot`、`adb install`、
   `adb push`、`adb shell`（裸命令）；
4. 不以"为了采集"为理由修改任何属性、文件、服务、日志缓冲区。

### 1.2 包装器的实际行为（读源码后的结论）

`adb_ro.sh` 只接受四个动作：

| 动作 | 行为 | 是否写设备 |
|---|---|---|
| `devices` | `adb devices -l` | 否 |
| `shell "<cmd>"` | 白名单/黑名单检查后 `adb shell` | 取决于命令 |
| `exec-out "<cmd>"` | 同样检查后 `adb exec-out` | 取决于命令 |
| `pull <remote> <local>` | `adb pull`，读设备、写本地 | 否（只写本地） |

> ⚠️ `pull` 分支**完全不调用** `check_readonly`：源路径不受包装器校验。
> 因此本计划额外规定只拉白名单路径，并由采集脚本的 `validate_remote()`
> 拒绝 `/data/system*`、`/data/misc*`、`/data/data*`、`/dev/block*` 等。

拒绝时退出码 **2**，并打印 `REFUSED (read-only policy)`；其他非零码是
adb 自身错误（设备未授权、路径不存在等）。

它的三层拦截：

1. **显式黑名单**：对整条命令做**小写子串匹配**，命中即拒绝；
2. **白名单首词**：命令第一个词必须在允许列表；
3. **动作白名单**：只允许 `devices/shell/exec-out/pull`。

注意：源码里的 `READONLY_CMDS` 数组虽然存在，但**没有参与判断**，
真正生效的是白名单 `case` 列表；不要以为改那个数组就能收紧策略。

仓库内 `scripts/adb_ro.sh` 是同一份包装器的快照
（sha256 `3296c58d…430d67`），仅供审计与复现；
实际执行始终用 `~/.codewhale/scripts/car/adb_ro.sh`，避免两份副本漂移。

用户实测：11 个写命令全部拒绝（rc=2），7 个读命令全部放行。

### 1.3 包装器的四个能力缺口（必须在执行前处理）

> 这些是**包装器本身**的问题，不是设备问题。修包装器只改本机脚本，
> 不触碰车机，符合只读约束。

#### 缺口 1：`screencap` 不在白名单，截图实际会被拒绝

源码的白名单首词是：

```
getprop uname uptime id whoami date ps top df du stat ls ll find
dumpsys lshal pm cmd service dmesg logcat ip ifconfig netstat ss ping
wm cat head tail less more echo wc grep awk sed sort uniq cut tr
```

`exec-out "screencap -p"` 的首词是 `screencap`，**不在列表**，会直接 rc=2。
所以包装器注释里的示例目前跑不通。

处置（二选一，需用户确认）：

- **方案 A（推荐）**：在本机包装器里把 `screencap` 加入白名单首词与
  `READONLY_CMDS`，然后：
  ```bash
  "$RO" exec-out "screencap -p" > "$RUN/B-hardware/B12-screen.png"
  ```
  `screencap -p` 只读 framebuffer，输出 PNG 到 stdout，不落设备文件；
- **方案 B**：放弃截图，只保留 `wm size` / `wm density` / `dumpsys display`。

**不要**为了截图执行 `screencap /sdcard/x.png`——那会在设备上建文件，
违反只读约束。

#### 缺口 2：包装器不做复合命令拆分

`check_readonly` 只看**第一个词**。例如：

```
shell "getprop; cmd wifi set-wifi-enabled disabled"
```

首词是 `getprop`，白名单通过；`cmd` 的黑名单里没有这一条，
于是复合命令可能绕过检查。**采集规范必须额外禁止**：

- `;`、`&&`、`||`（命令串联/条件执行）；
- `$()`、反引号（命令替换）；
- `|` 仅允许**纯读取阶段**的管道（如 `getprop | grep`）。

本计划所有命令都是一条单命令，或一条纯读取管道。

#### 缺口 3：部分白名单首词本身可写

包装器允许首词 `cmd`、`service`、`pm`、`date`、`sed`、`sort`、`awk`、`find`、
`wm`、`dmesg`、`ip`、`ifconfig`，但这些工具都带写子命令。而且包装器的黑名单
只覆盖少数固定串，下面这些**能直接通过包装器**：

```
service call <name> <code> ...
cmd <service> set-* / add-* / remove-*
pm install / uninstall / clear / disable ...
wm size 1080x1920
ip link set ...
```

所以只靠包装器不够。本仓库的 `scripts/collect_adb.sh` 增加了第二道门
`validate_cmd()`（首词白名单 + 参数级拒绝 + 拒绝复合命令），采集时额外遵守：

- `cmd`：只允许 `--help`、`get-property-value`；禁止 `set-*`、`add-*`、`remove-*`；
- `service`：只允许 `service list` / `service check`；**禁止 `service call`**（会调用 Binder 事务）；
- `pm`：只允许 `list`、`path`、`dump`、`sig`；禁止安装/卸载/清理/编译/授权；
- `dmesg`：只允许无参数或 `-T` 等只读格式；禁止 `-c`、`-n`、`-D`、`-E`；
- `date`：只允许无参数；禁止 `-s`；
- `sed`：禁止 `-i`；`sort`：禁止 `-o`；`awk`：禁止 `system(` 与输出重定向；
- `find`：禁止 `-delete`、`-exec`、`-execdir`、`-ok`、`-fprint*`；
- `wm`：只允许 `size`（无参数）、`density`（无参数）；禁止带数值的写形式；
- `top` 必须带 `-n`；`ping` 必须带 `-c`；`screencap` 只允许 `screencap -p`。

#### 缺口 4：黑名单是子串匹配，会误伤正常读命令

例如命令里出现 `restart `、`tcp `、`add `、`form ` 等子串，可能命中
`start `、`cp `、`dd `、`rm ` 而被拒。处置：

- 尽量用**全量 dump + 本地 grep**，不要把复杂正则塞进设备命令；
- 若收到 rc=2，先看 `REASON`，改写命令，不要反复重试；
- 记录为"策略拒绝"，不是设备故障。

#### 缺口 5：`pull` 不校验源路径

包装器的 `pull` 直接执行 `adb pull "$1" "$2"`，不经过 `check_readonly`。
这意味着：

- `pull /data/system/...`、`pull /dev/block/by-name/...` 不会被包装器拒绝；
- 只能靠采集方自律与 `collect_adb.sh` 的 `validate_remote()`。

本计划的 pull 白名单见 §4 H/E/F 组，均为系统配置、init 脚本、APK 或 OTA 工作目录；
任何账号/密钥/原始块设备一律不拉。

#### 缺口 6：`exec-out` 会把 stderr 混进输出

若 `exec-out` 命令失败，adb 的错误信息可能写进 stdout，截图文件变成
"半个 PNG + 文本"。`collect_adb.sh` 将 stderr 单独写入 `<file>.err`，
并校验 PNG 魔数 `89504e470d0a1a0a`；不通过则标记失败。

### 1.4 禁止清单（"看起来读、实际改状态"）

| 禁止操作 | 后果 | 只读替代 |
|---|---|---|
| `logcat -c` / `--clear` / `-b main -c` / `-b all -c` | 清空日志缓冲区，丢证 | `logcat -d` |
| `logcat -G` / `-f` / `-r` | 改缓冲区大小 / 写设备文件 / 轮转 | `logcat -d` 输出到 stdout |
| `dumpsys batterystats --reset` | 清电池统计 | `dumpsys batterystats` |
| `dumpsys dropbox --clear` | 清 dropbox | `dumpsys dropbox --print` |
| `dumpsys procstats --reset` | 清进程统计 | `dumpsys procstats --hours 3` |
| `dumpsys gfxinfo <pkg> reset` | 清帧统计 | `dumpsys gfxinfo <pkg>` |
| `bugreport` | 在 `/data/local/tmp` 生成大文件 | 分项 dump + `logcat -d` |
| `screencap <file>` | 在设备上建文件 | `exec-out "screencap -p"`（需先修白名单） |
| 持续 `top`（无 `-n`） | 长期占用 CPU | `top -b -n 1` |
| `ping` 大量/泛洪（`-f`、`-i 0`） | 网络负载、被判定扫描 | `ping -c 4 {gateway}`（可选） |
| `dmesg -c` / `-n` / `-D` / `-E` | 清内核环形缓冲 / 改日志级别 | `dmesg` |
| `date -s` | 改系统时间 | `date` |
| `sed -i` / `sort -o` | 改设备文件 | `sed`/`sort` 只输出到 stdout |
| `find ... -delete` / `-exec` / `-ok` | 删除/执行 | `find ... -type f` |
| `wm size WxH` / `wm density N` / `wm overscan` | 改分辨率/密度/过扫描 | `wm size`、`wm density` |
| `ip link set` / `ip addr add\|del` / `ip route add\|del` | 改网络 | `ip addr`、`ip route` |
| `ifconfig ... up\|down` | 改网卡状态 | `ifconfig`（无参数） |
| `service call` | 直接调 Binder，可能改状态 | `service list` |
| `cmd <service> set-*` / `add-*` / `remove-*` | 改服务状态 | `cmd <service> --help` / `get-*` / `list-*` |
| `pm install/uninstall/clear/disable/enable/grant/revoke/compile/trim-caches` | 改应用状态 | `pm list packages`、`pm path`、`pm dump` |
| `setprop` / `settings put/delete/reset` | 改属性/设置 | `getprop`、`dumpsys settings` |
| `su` / `su -c` / `adb root` / `adb remount` | 提权/改挂载 | 只用 shell 权限 |
| `cat /dev/block/*` | 读原始块设备，可能巨大且含敏感数据 | `ls -l /dev/block/by-name`、`df` |
| `pull /data/system/*` / `/data/misc/*` | 拉取账号/密钥等敏感数据 | 只拉系统配置与日志 |
| `rm`/`mv`/`cp`/`dd`/`mount -o rw`/`reboot` | 修改设备 | 无替代，直接不做 |

### 1.5 命令书写规范

```bash
RO=~/.codewhale/scripts/car/adb_ro.sh
RUN=collected/$(date +%Y%m%d-%H%M)
```

- 每条设备命令单独调用一次 `"$RO"`；
- 不在设备命令里用 `;`、`&&`、`||`、`$()`、反引号；
- 本地重定向 `> "$RUN/..."` 是允许的：它由本机 shell 处理，
  **不会**传给设备（包装器的 `>` 黑名单只检查设备命令字符串）；
- `grep` 无匹配时 rc=1，这是正常结果，不是采集失败；
- rc=2 是策略拒绝，必须换命令，不能 `-f` 绕过；
- 失败命令也要记入 `index.tsv`，保留原始输出。

本仓库的骨架脚本默认 dry-run，不会连接设备：

```bash
scripts/collect_adb.sh                 # 打印全部将执行的命令（不连设备）
scripts/collect_adb.sh --self-test     # 本地校验第二道门（37 拒绝 + 27 放行）
scripts/collect_adb.sh --execute --areas A,B,C,F   # 真正采集（需先满足 §2）
scripts/collect_adb.sh --execute --pull-apks       # 额外拉 APK（需 5 GiB 本地余量）
```

---

## 2. 第二硬约束：连接前置条件存在矛盾

### 2.1 事实

已解出的 `/vendor/etc/init/init.sgmw.vehicle.svwifiadb.rc` 监听的是**系统属性**：

```
on property:sys.wifiadb.enable=true
    setprop service.adb.tcp.port 5557
    restart adbd

on property:persist.sys.debug.wifiadb.enable=true
    setprop service.adb.tcp.port 5557
    restart adbd
```

要点：

- 只有把 `sys.wifiadb.enable` 或 `persist.sys.debug.wifiadb.enable`
  置为 `true`（`setprop`）才会触发这段 rc；
- **`settings put` 写的是 Settings Provider 数据库，不是 system property，
  不会触发该 rc**，因此"用 `settings put` 打开 5557"这条路径不成立；
- 触发后执行 `restart adbd`，连接会短暂中断；
- 这是**唯一**可能被讨论的状态修改，且必须由用户决定/执行。

因此"怎么连上"不能由采集脚本自己决定，必须由用户选路径。

### 2.2 三条路径与取舍

| 路径 | 前提 | 合规性 | 风险 | 操作 |
|---|---|---|---|---|
| **A. USB ADB** | 车机有 USB 调试口，且已授权本机 RSA | **最高**，完全不动设备 | 无（仅连接） | 插线 → 车机弹"允许 USB 调试" → 用户点允许 → `adb_ro.sh devices` 能看到设备 |
| **B. Wi-Fi ADB 已开** | 出厂/上次已设 `persist.sys.debug.wifiadb.enable=true`，或当前 `sys.wifiadb.enable=true` | **高**，只读探测，不改状态 | 网络暴露 5557；需知道车机 IP | 主机侧 `nc -z` 探测端口；确认监听后 `adb connect <ip>:5557`（仅主机侧动作） |
| **C. 都没开** | — | **取决于用户授权** | 改属性 = 违反只读；`restart adbd` 会短暂断连 | **用户本人**在车机 UI/工程模式打开；或用户明确授权后，由**用户本人**执行一次 `setprop sys.wifiadb.enable true`（或 `persist.sys.debug.wifiadb.enable true`）。`settings put` 无效。采集方**不自行执行** |

**决策规则：**

- 优先 A；A 不可用再用主机侧探测 B；B 不可用**停下问用户**，不尝试 C 的自动方案；
- 即使 C 获得授权，也只能由用户执行那一条 `setprop`，并填写
  `collected/<RUN>/00-meta/user-authorized-change.md`：
  时间、设备序列号、属性名、原值、新值、执行人、授权原话；
- 不执行 `adb root`、不 remount、不改 `ro.debuggable`、不装任何 APK。

### 2.3 只读探测命令（分主机侧/连接后）

**主机侧（不需要任何设备 shell）：**

```bash
"$RO" devices                 # 包装器动作；看 USB 是否已授权
nc -z -G 3 <ip> 5557          # macOS；只探测 TCP，不发应用层数据
adb connect <ip>:5557         # 仅主机侧客户端动作，包装器没有 connect 动作
```

> `adb connect` 是**唯一的裸 adb 例外**：它只在本机建立连接，不向设备发采集命令，
> 也不修改设备状态。连接建立后，所有设备命令仍必须走 `adb_ro.sh`。
> 若有多台设备，先 `export ANDROID_SERIAL=<serial>`。

**连接后（设备侧，仍走包装器）：**

```bash
"$RO" shell "getprop | grep -Ei -e adb -e wifiadb"
"$RO" shell "getprop service.adb.tcp.port"
"$RO" shell "getprop persist.sys.debug.wifiadb.enable"
"$RO" shell "getprop sys.wifiadb.enable"
"$RO" shell "getprop init.svc.adbd"
"$RO" shell "ip addr"
"$RO" shell "ss -lntu"
```

判读：

- `init.svc.adbd=running` 且 `ss` 里出现 `:5557` → B 可用；
- `service.adb.tcp.port=5557` 但没监听 → adbd 未重启，仍需 C；
- 只有 `init.svc.adbd=running`、没有 5557 → 只能 USB 或 C。

### 2.4 需要用户拍板的问题

1. 车机是否有可用的 USB 调试口？是否已授权本机？
2. 是否允许走 Wi-Fi 5557？车机当前 IP 是多少？
3. 若都没开：是由你在车机 UI/工程模式打开，还是你明确授权并**由你本人**
   执行一次 `setprop sys.wifiadb.enable true`？（默认：**不执行**；
   `settings put` 不会触发 5557，不要采用）
4. 采集数据里可能含 VIN、位置、Wi-Fi MAC、账号痕迹；是否允许原样落盘？
   （默认：落盘但在对外文档中脱敏）

**在这四个问题回答前，不进行任何连接尝试。**

### 2.5 连上后的最小验证

```bash
"$RO" devices
"$RO" shell "getprop ro.serialno"
"$RO" shell "getprop ro.build.version.release"
"$RO" shell "getprop ro.build.fingerprint"
"$RO" shell "id"
```

确认序列号与目标车机一致，避免连到别的设备。

---

## 3. 采集总览

| 组 | 内容 | 主要映射 | 优先级 | 预计耗时 | 预计体积 |
|---|---|---|---|---|---|
| A | 身份与构建 | U-12、U-18 背景 | P0 | 1 min | < 1 MB |
| B | 硬件与外设 | ARCHITECTURE 复核 | P0 | 2 min | < 5 MB |
| C | 进程与服务 | SERVICES 复核、U-17 | P0 | 2 min | 5–20 MB |
| D | 车辆信号（VHAL） | 后续功能开发 | P1 | 5 min | 5–50 MB |
| E | 应用层 / APK | APPS 补全 | P2 | 30–60 min | ~3 GB（以 E06 实测为准） |
| F | OTA 链路 | **U-09/U-16/U-17** | P0 | 10 min | 10–100 MB |
| G | 运行时日志 | U-15/U-16/U-17、稳定性 | P0 | 5 min | 50–200 MB |
| H | 文件系统快照 | **U-18（仅确认存在性）**、FILESYSTEM 补全 | P1 | 5 min | 5–20 MB |
| I | 网络 | 连接地址、暴露面 | P1 | 1 min | < 1 MB |
| J | 性能基线 | 二次开发对照 | P2 | 5 min | 5–20 MB |

> 体积是上限估计；`logcat -b all` 与 `dumpsys` 的实际大小取决于运行时长。
> `collect_adb.sh` 的磁盘门槛：默认 1 GiB；`--pull-apks` 时 5 GiB。
> APK 是否全拉，先看 E06/E02 的实测总量再决定。

---

## 4. 采集维度明细

> 约定：
> - `$RO`、`$RUN` 见 §1.5；
> - 所有 `>` 都是**本地**重定向；
> - "输出"列省略前缀 `$RUN/`；
> - 需要用户决策的项标 **⏸**。

### A. 身份与构建

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| A00 | 采集前读序列号，与 `devices` 交叉核对，防连错车 | `"$RO" shell "getprop ro.serialno"` | `00-meta/ro-serialno.txt` |
| A01 | 列出设备与序列号，确认目标 | `"$RO" devices` | `00-meta/devices.txt` |
| A02 | 全量属性；后续所有过滤都在本地做，减少设备命令 | `"$RO" shell "getprop"` | `A-identity/A02-getprop-all.txt` |
| A03 | 内核与命令行；确认 `ro.hardware`、slot、SELinux 启动参数 | `"$RO" shell "uname -a"` | `A-identity/A03-uname.txt` |
| A04 | 内核版本 | `"$RO" shell "cat /proc/version"` | `A-identity/A04-proc-version.txt` |
| A05 | 启动 cmdline；对照 `ro.boot.*` | `"$RO" shell "cat /proc/cmdline"` | `A-identity/A05-cmdline.txt` |
| A06 | 当前 shell 权限（是否 root） | `"$RO" shell "id"` | `A-identity/A06-id.txt` |
| A07 | 当前用户 | `"$RO" shell "whoami"` | `A-identity/A07-whoami.txt` |
| A08 | SELinux 强制状态（0=permissive，1=enforcing） | `"$RO" shell "cat /sys/fs/selinux/enforce"` | `A-identity/A08-selinux-enforce.txt` |
| A09 | 是否存在 su 二进制（**只 ls，不执行**） | `"$RO" shell "ls -l /system/bin/su /system/xbin/su /sbin/su"` | `A-identity/A09-su-binaries.txt` |
| A10a | `ro.debuggable` 实际值 | `"$RO" shell "getprop ro.debuggable"` | `A-identity/A10a-ro-debuggable.txt` |
| A10b | `ro.secure` 实际值 | `"$RO" shell "getprop ro.secure"` | `A-identity/A10b-ro-secure.txt` |
| A10c | `ro.build.type` 实际值 | `"$RO" shell "getprop ro.build.type"` | `A-identity/A10c-ro-build-type.txt` |
| A10d | `ro.build.tags` 实际值 | `"$RO" shell "getprop ro.build.tags"` | `A-identity/A10d-ro-build-tags.txt` |
| A11 | ADB/Wi-Fi ADB 状态 | `"$RO" shell "getprop | grep -Ei -e adb -e wifiadb"` | `A-identity/A11-adb-props.txt` |

**判读要点：**

- `ro.debuggable=1` + `ro.build.tags=test-keys` 只说明"系统镜像允许调试"，
  **不等于**当前 shell 有 root；`id` 若为 `uid=2000(shell)` 就是普通 shell；
- 不执行 `su` 验证；`su` 是否存在只作静态记录；
- SELinux 若为 permissive，会显著降低后续采集阻力，但仍然是只读。

### B. 硬件与外设

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| B01 | CPU 型号/核数 | `"$RO" shell "cat /proc/cpuinfo"` | `B-hardware/B01-cpuinfo.txt` |
| B02 | 内存总量 | `"$RO" shell "cat /proc/meminfo"` | `B-hardware/B02-meminfo.txt` |
| B03 | 分区使用率，确认 `/data` 余量 | `"$RO" shell "df -h"` | `B-hardware/B03-df.txt` |
| B04 | 分区表（by-name） | `"$RO" shell "ls -l /dev/block/by-name"` | `B-hardware/B04-by-name.txt` |
| B05 | 内核分区视图 | `"$RO" shell "cat /proc/partitions"` | `B-hardware/B05-partitions.txt` |
| B06 | CAN/MCU/UART/SPI 设备节点是否存在及权限 | `"$RO" shell "ls -l /dev/cis_can_mpu /dev/cis_mcu_mpu /dev/cis_rpc_node /dev/ttyS1 /dev/ttyC0 /dev/spidev32764.0"` | `B-hardware/B06-dev-nodes.txt` |
| B07 | MCU sysfs 节点 | `"$RO" shell "ls -l /sys/class/misc/cis_mcu_mpu/"` | `B-hardware/B07-cis-sysfs.txt` |
| B08 | MCU 版本节点（只读） | `"$RO" shell "cat /sys/class/misc/cis_mcu_mpu/sw_version"` | `B-hardware/B08-mcu-sw-version.txt` |
| B09 | 屏幕分辨率 | `"$RO" shell "wm size"` | `B-hardware/B09-wm-size.txt` |
| B10 | 屏幕密度 | `"$RO" shell "wm density"` | `B-hardware/B10-wm-density.txt` |
| B11 | 显示服务详细信息 | `"$RO" shell "dumpsys display"` | `B-hardware/B11-display.txt` |
| B12 | 截图（**需先修包装器白名单**，见 §1.3） | `"$RO" exec-out "screencap -p"` | `B-hardware/B12-screen.png` |
| B13 | 设备树型号（若存在） | `"$RO" shell "cat /proc/device-tree/model"` | `B-hardware/B13-dt-model.txt` |
| B14 | `/dev` 全量清单（找仪表/USB/MCU 相关节点） | `"$RO" shell "ls -la /dev"` | `B-hardware/B14-dev-list.txt` |
| B15 | USB 设备树（看是否挂过仪表/诊断设备） | `"$RO" shell "ls -la /sys/bus/usb/devices"` | `B-hardware/B15-usb-devices.txt` |
| B16 | USB 服务状态 | `"$RO" shell "dumpsys usb"` | `B-hardware/B16-usb-dump.txt` |

> B08 若因权限失败，保留错误输出即可；不要 `su`。
> B12 在包装器未修前**不要执行**，否则只会得到 rc=2。
> B14/B15/B16 用于 U-16 的"物理链路"旁证：若车机曾通过 USB 与仪表/诊断设备通信，
> 这里可能留下痕迹；看不到也不代表不存在（可能走 CAN/UART）。

### C. 进程与服务

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| C01 | 全量进程快照 | `"$RO" shell "ps -A"` | `C-processes/C01-ps.txt` |
| C02 | 所有 Activity Service 的实际状态 | `"$RO" shell "dumpsys activity services"` | `C-processes/C02-activity-services.txt` |
| C03 | Binder 服务列表 | `"$RO" shell "service list"` | `C-processes/C03-service-list.txt` |
| C04 | init 管理的服务是否在跑 | `"$RO" shell "getprop | grep init.svc"` | `C-processes/C04-init-svc.txt` |
| C05 | HAL 列表与版本 | `"$RO" shell "lshal"` | `C-processes/C05-lshal.txt` |
| C06 | 车辆/FOTA 相关进程 | 从 C01 本地过滤，不额外发命令 | `C-processes/C06-filtered-ps.txt` |

**本地过滤建议：**

```bash
grep -Ei 'fota|carota|update_engine|systemupdater|vehicle|car_service|mcu|can|avm|instrument' \
  "$RUN/C-processes/C01-ps.txt" > "$RUN/C-processes/C06-filtered-ps.txt"
```

**对照点：**

- `SERVICES.md` 里 `update_mcu`、`update_lcd` 是 `disabled+oneshot`，
  平时**不应**在 `init.svc` 中出现 `running`；若出现，说明正在升级；
- `svadbdebug` 的 `persist.sv.adb_debug=0/1` 双分支问题（SERVICES §3）
  可在属性与进程里观察实际行为；
- `display_detect`、`fix_service`、`cis_dump_data_service`、`mac_obtain`
  标称 class 自启，`ps` 里应能看到。

### D. 车辆信号（核心）

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| D01 | 确认 VHAL 存在与版本 | `"$RO" shell "lshal | grep -i vehicle"` | `D-vehicle/D01-vhal.txt` |
| D02 | CarService 全量 dump；**输出格式未知**，是否含属性列表/当前值以实际内容为准 | `"$RO" shell "dumpsys car_service"` | `D-vehicle/D02-car-service.txt` |
| D03 | CarService dump 支持哪些子命令 | `"$RO" shell "dumpsys car_service --help"` | `D-vehicle/D03-car-help.txt` |
| D04 | `cmd car_service` 支持哪些子命令（**只看 help**） | `"$RO" shell "cmd car_service --help"` | `D-vehicle/D04-cmd-help.txt` |
| D05 | CarService 包信息 | `"$RO" shell "dumpsys package com.android.car"` | `D-vehicle/D05-car-package.txt` |
| D06 | CarService 运行中的服务 | `"$RO" shell "dumpsys activity services com.android.car"` | `D-vehicle/D06-car-services.txt` |
| D07 | 车辆相关属性 | 从 A02 本地过滤 `car|vehicle|can` | `D-vehicle/D07-vehicle-props.txt` |
| D08 | 读单个属性值（**仅当 D04 确认存在 `get-property-value` 后，手动替换 `{ID}`**） | `"$RO" shell "cmd car_service get-property-value {ID}"` | `D-vehicle/D08-prop-{ID}.txt` |
| D09 | CarService 的全部子 dump（兜底 D02 不含值的情况） | `"$RO" shell "dumpsys car_service --all"` | `D-vehicle/D09-car-all.txt` |

**严格限制与兜底顺序：**

- D04 只允许 `--help`；若 help 里出现 `set-property-value`，
  **绝不允许执行**；
- 若 D02/D09 不含属性值：先看 D03/D04 的 help，确认是否有
  `list-properties` / `get-property-value`；有则按 help 给出的语法逐个读，
  没有就**停**——不要自己猜属性 ID，也不要用 `service call`；
- 占位符 `{ID}` 必须在执行前替换成 help 中列出的真实 ID；
  未替换的 `{...}` 会破坏命令，且 `<>` 形式会被包装器黑名单拒绝；
- D02/D09 可能包含 VIN、车速、挡位、空调等当前值，
  属于敏感数据，按 §7 处理。

### E. 应用层

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| E01 | 全部包与实际 APK 路径 | `"$RO" shell "pm list packages -f"` | `E-apps/packages.txt` |
| E02 | **包数**（`package:` 行数） | `"$RO" shell "pm list packages -f | wc -l"` | `E-apps/package-count.txt` |
| E02b | **APK 文件数**（与包数不是一个口径） | `"$RO" shell "find /system/app /system/priv-app /vendor/overlay /vendor/theme -name '*.apk' | wc -l"` | `E-apps/apk-file-count.txt` |
| E03 | SGMW/PATEO/Carota/FOTA 包 | `"$RO" shell "pm list packages -f | grep -E -e sgmw -e pateo -e carota -e fota"` | `E-apps/key-packages.txt` |
| E04 | 关键包详情（版本/权限/签名） | `"$RO" shell "dumpsys package com.sgmw.lingos.fota"` 等，逐包执行 | `E-apps/pkg-<name>.txt` |
| E05 | 更新后的实际 APK 路径（逐包） | `"$RO" shell "pm path com.sgmw.lingos.fota"` 等 | `E-apps/path-<name>.txt` |
| E06 | 各组体积（含主题/overlay/data/app） | `"$RO" shell "du -sh /system/priv-app /system/app /vendor/theme /vendor/overlay /data/app"` | `E-apps/du.txt` |
| E07 | `/data/app` 是否有更新版本 | `"$RO" shell "ls -l /data/app"` | `E-apps/data-app.txt` |
| E08-list | 枚举实际 APK 路径（含主题、overlay、split） | `"$RO" shell "find /system/app /system/priv-app /vendor/overlay /vendor/theme -name '*.apk'"` | `E-apps/apk-paths.txt` |
| E08 | 按 E08-list 的路径逐条拉取（**先算总量，再决定**） | `"$RO" pull <path> <local>`，保留原目录结构 | `E-apps/apk/` |
| E09 | APK 校验清单 | 本地 `shasum -a 256`（不解析签名） | `E-apps/apk-sha256.txt` |

**关于数量矛盾：**

`docs/APPS.md` 的镜像是 **94 个 APK**：67 个系统 + 26 个主题 + 1 个 overlay，
**不是**"67 + 27"。用户口述是 **96 个**。两者可能差在：

- 主题叠加包是否计入（26 主题 + 1 overlay 易被算成 27）；
- `/data/app` 的更新版本是否另算；
- 是否存在被 disable/uninstall 的预装包；
- split APK 的 base/split 计数方式；
- `pm list packages` 统计的是**包**，`find *.apk` 统计的是**文件**，
  两者本来就不应直接相等。

因此 E01/E02/E02b 以**设备实际输出**为准，不预设 94 或 96。

**拉取策略：**

1. 先看 E06/E02/E02b 与本地 `df -h .`；
2. 优先拉 OTA/HMI 关键包（`SGMWFota`、`SGMWCarota`、`CarService`、
   `CarStateService`、`SGMWLauncher`、`SGMWVehicleSetting`、`SGMWHvac`），
   约 **390 MB**（按镜像体积估算，以 E06 为准）；
3. 再拉其余系统 APK；
4. 最后拉主题包（`/vendor/theme`，镜像约 347 MB）与 overlay；
5. E08 必须由 E08-list 的路径驱动，覆盖 `base.apk` 与 `split_*.apk`；
   不能只按包名猜一个 `pm path`；
6. 任一 `pull` 失败（权限/路径），记 rc 与错误，不重试超过 1 次。

> APK 已在 `extracted/tice/fs/apks/` 有镜像副本；此步的目的是拿到
> **设备上实际运行/更新后的版本**，不是重复镜像。若 E01 路径与镜像一致，
> 可跳过对应 pull，节省体积。

### F. OTA 链路（最高价值）

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| F01 | FOTA 进程是否在跑 | 从 C01 本地过滤 `fota|carota|update_engine|systemupdater` | `F-ota/F01-ps.txt` |
| F02 | SGMWFota 包信息（版本/权限/组件） | `"$RO" shell "dumpsys package com.sgmw.lingos.fota"` | `F-ota/F02-fota-package.txt` |
| F03 | SGMWCarota 包信息 | `"$RO" shell "dumpsys package com.carota.sgmw"` | `F-ota/F03-carota-package.txt` |
| F04 | SystemUpdater 包信息 | `"$RO" shell "dumpsys package com.android.car.systemupdater"` | `F-ota/F04-systemupdater-package.txt` |
| F05 | OTA 相关属性（当前版本/进度/完成标志） | 从 A02 本地过滤 `ota|update|mcu|display|instrument|version` | `F-ota/F05-ota-props.txt` |
| F06 | OTA 工作目录 `/otadata` | `"$RO" shell "ls -la /otadata"` | `F-ota/F06-otadata.txt` |
| F07 | 升级包残留（限深度） | `"$RO" shell "find /otadata -maxdepth 3 -type f"` | `F-ota/F07-otadata-files.txt` |
| F08 | FOTA 应用数据目录（大概率无权限） | `"$RO" shell "ls -la /data/data/com.sgmw.lingos.fota"` | `F-ota/F08-fota-data.txt` |
| F08b | `/data` 下升级相关文件（非 root 只能看到部分） | `"$RO" shell "find /data -maxdepth 4 -type f -name '*update*'"` | `F-ota/F08b-data-update.txt` |
| F08c | `/data` 下残留 zip | `"$RO" shell "find /data -maxdepth 4 -type f -name '*.zip'"` | `F-ota/F08c-data-zip.txt` |
| F08d | `/data` 下 payload | `"$RO" shell "find /data -maxdepth 4 -type f -name 'payload.bin'"` | `F-ota/F08d-data-payload.txt` |
| F09-recovery | recovery 缓存清单 | `"$RO" shell "ls -la /cache/recovery"` | `F-ota/F09-cache-recovery.txt` |
| F09-mcu | recovery 里的 MCU 日志（若存在） | `"$RO" shell "cat /cache/recovery/mcu.log"` | `F-ota/F09-mcu-log.txt` |
| F10 | 当前 slot | `"$RO" shell "getprop ro.boot.slot_suffix"` | `F-ota/F10-slot.txt` |
| F11 | 内核里 MCU/CAN 相关行 | 从 G04 本地过滤 `ttyS1|mcu|can` | `F-ota/F11-dmesg-filtered.txt` |
| F12 | 仪表/屏版本属性 | 从 A02 本地过滤 `instrument|meter|cluster|display` | `F-ota/F12-instrument-props.txt` |
| F13 | 车机侧仪表状态（CarService dump） | 从 D02 本地过滤 `instrument|meter|cluster|upgrade` | `F-ota/F13-car-instrument.txt` |
| F14 | OTA 全量日志（先抓全，再本地筛） | 从 G01 本地过滤 | `F-ota/F14-ota-log.txt` |
| F15 | 升级二进制/脚本清单 | `"$RO" shell "ls -l /system/bin/upgrade_mcu /system/bin/upgrade_lcd /system/bin/update_mcu.sh /system/bin/update_lcd.sh"` | `F-ota/F15-upgrade-files.txt` |
| F16 | 拉取 MCU 升级脚本（只读副本） | `"$RO" pull /system/bin/update_mcu.sh …` | `F-ota/update_mcu.sh` |
| F17 | 拉取屏幕升级脚本（只读副本） | `"$RO" pull /system/bin/update_lcd.sh …` | `F-ota/update_lcd.sh` |
| F18 | 拉取 `update_config.txt`（**手动**，先由 F07 找到路径） | `"$RO" pull <F07 中的路径> …` | `F-ota/update_config.txt` |
| F19 | 拉取 `instrument.zip` / `display_update.bin`（**手动**，先由 F07 找到路径） | `"$RO" pull <F07 中的路径> …` | `F-ota/` |
| F20a | update_engine 是否在跑 | `"$RO" shell "getprop init.svc.update_engine"` | `F-ota/F20-update-engine-svc.txt` |
| F20b | update_engine 二进制信息 | `"$RO" shell "ls -l /system/bin/update_engine"` | `F-ota/F20-update-engine-bin.txt` |
| F20c | update_engine 日志 | `"$RO" shell "logcat -d -s update_engine"` | `F-ota/F20-update-engine-log.txt` |
| F21 | FOTA 自定义 tag 日志 | `"$RO" shell "logcat -d -s Fota"` | `F-ota/F21-fota-tag.txt` |

F18/F19 的路径必须来自 F07 的实际输出，**不要猜**；`<路径>` 在执行前替换，
不能用 `<>` 形式直接交给包装器（会被黑名单拒绝）。

**本地过滤建议：**

```bash
grep -Ei 'fota|carota|update_engine|systemupdater|instrument|ICSystem|ICsystem|timeNeeded|targetVersion|upgrade|meter|mcu' \
  "$RUN/G-logs/G01-logcat-all.txt" > "$RUN/F-ota/F14-ota-log.txt"
```

**这一组要回答的问题：**

- U-16：`SGMWFota` 的 `Instrument*` 代码到底调用了什么？
  日志里是否出现 `Instrument screen installation`、
  `The meter is at the upgrade node`、`Waiting Meter getSoftwareVersion`？
  之后有没有 CAN 诊断、UART、USB 或某个 `/dev` 节点的访问痕迹？
  （旁证：B14–B16 的 USB 设备树、F11 的 dmesg；更强的证据是
  把 SGMWFota APK 拉到本地反编译，查 `Instrument` 类的实现——
  这一步在 E08 之后本地做，不碰设备。）
- U-17：`SGMWFota`、`SGMWCarota`、`update_engine` 谁先谁后？
  `sys.iov.sv.ota.completed` 由谁置位？
- U-09：有没有一次真实的仪表升级尝试？日志里 `ICSystem`/`ICsystem`、
  `timeNeeded`/`TimeNeeded` 哪个被读取？失败码是什么？
  能否在 F07/F18 的 `update_config.txt` 里看到字段名？
- U-12：车端显示的仪表版本与三份包里的哪个一致？

> 如果车上从未发生过仪表升级，F 组只能拿到静态配置，U-16 仍然未解。
> 这是**证据有没有**的问题，不是采集方法的问题。
> 反编译 APK 只能证明"代码想怎么做"，不能证明"实际链路怎么走"；
> 没有仪表侧日志，物理链路的最后一跳仍不可见。

### G. 运行时日志

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| G01 | 全 buffer 日志（**只读 dump，不清空**） | `"$RO" shell "logcat -d -b all -v threadtime"` | `G-logs/G01-logcat-all.txt` |
| G02 | crash buffer | `"$RO" shell "logcat -d -b crash -v threadtime"` | `G-logs/G02-logcat-crash.txt` |
| G03 | events buffer（开机/OTA 事件） | `"$RO" shell "logcat -d -b events -v threadtime"` | `G-logs/G03-logcat-events.txt` |
| G04 | 内核环形缓冲 | `"$RO" shell "dmesg"` | `G-logs/G04-dmesg.txt` |
| G05 | ANR 记录 | `"$RO" shell "dumpsys dropbox --print system_app_anr"` | `G-logs/G05-anr.txt` |
| G06 | 应用崩溃记录 | `"$RO" shell "dumpsys dropbox --print system_app_crash"` | `G-logs/G06-crash.txt` |
| G07 | tombstone 记录 | `"$RO" shell "dumpsys dropbox --print SYSTEM_TOMBSTONE"` | `G-logs/G07-tombstone.txt` |
| G08 | tombstone/ANR 目录（可能无权限） | `"$RO" shell "ls -la /data/anr /data/tombstones"` | `G-logs/G08-anr-tombstones.txt` |
| G09 | 运行时长 | `"$RO" shell "cat /proc/uptime"` | `G-logs/G09-uptime.txt` |

**注意：**

- 绝不 `logcat -c`；G01 抓完前不要让设备重启/清日志；
- 日志可能含 VIN、位置、账号、Wi-Fi MAC，按 §7 脱敏；
- `dumpsys dropbox --print` 某些条目可能很大，逐条抓，失败就记 rc；
- `dmesg` 若被 `dmesg_restrict=1` 限制，保留错误即可。

### H. 文件系统快照

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| H01 | 根目录清单，**先看 `/FWUpgradeInit.rc` 是否存在（U-18）** | `"$RO" shell "ls -la /"` | `H-fs/H01-root.txt` |
| H02 | 目标文件是否存在 | `"$RO" shell "ls -l /FWUpgradeInit.rc"` | `H-fs/H02-fwupgrade.txt` |
| H03 | 若存在则读取（只读） | `"$RO" shell "cat /FWUpgradeInit.rc"` | `H-fs/H03-fwupgrade-content.txt` |
| H04 | 挂载表（确认 ramdisk/系统分区） | `"$RO" shell "cat /proc/mounts"` | `H-fs/H04-mounts.txt` |
| H05 | 拉取 vendor init 全目录（约 90 个 rc，544 KB） | `"$RO" pull /vendor/etc/init "$RUN/H-fs/vendor-etc-init"` | `H-fs/vendor-etc-init/` |
| H06 | 拉取 system init 全目录（约 67 个 rc，292 KB） | `"$RO" pull /system/etc/init "$RUN/H-fs/system-etc-init"` | `H-fs/system-etc-init/` |
| H07 | vendor 属性 | `"$RO" pull /vendor/build.prop "$RUN/H-fs/vendor-build.prop"` | `H-fs/vendor-build.prop` |
| H08 | system 属性 | `"$RO" pull /system/build.prop "$RUN/H-fs/system-build.prop"` | `H-fs/system-build.prop` |
| H09 | 默认属性 | `"$RO" pull /default.prop "$RUN/H-fs/default.prop"` | `H-fs/default.prop` |
| H10 | VINTF manifest | `"$RO" pull /vendor/manifest.xml "$RUN/H-fs/vendor-manifest.xml"` | `H-fs/vendor-manifest.xml` |
| H11 | VINTF fragment 目录 | `"$RO" pull /vendor/odm/etc/vintf "$RUN/H-fs/vintf"` | `H-fs/vintf/` |
| H12 | 固件目录清单 | `"$RO" shell "ls -la /vendor/firmware"` | `H-fs/H12-firmware.txt` |
| H13 | `/vendor` 顶层 | `"$RO" shell "ls -la /vendor"` | `H-fs/H13-vendor-root.txt` |
| H14 | `/system` 顶层 | `"$RO" shell "ls -la /system"` | `H-fs/H14-system-root.txt` |
| H15 | `/otadata`、`/vrdata` 顶层 | `"$RO" shell "ls -la /otadata /vrdata"` | `H-fs/H15-data-mounts.txt` |
| H16 | `/vendor`、`/system` 目录树（限深 3，避免全盘遍历） | `"$RO" shell "find /vendor /system -maxdepth 3 -type d"` | `H-fs/H16-tree-dirs.txt` |
| H17 | 查找 AWTK 工具（只查不执行） | `"$RO" shell "find /system /vendor -maxdepth 5 -type f -name bin2xml -o -type f -name xml_to_bin"` | `H-fs/H17-awtk-tools.txt` |

**说明：**

- H05/H06 目录很小（合计约 **836 KB**：544 KB + 292 KB），适合全拉；
- `/vendor/firmware` 约 15 MB，镜像里已有，默认只列清单不拉；
- 不拉 `/data/system`、`/data/misc`、`/data/data`（敏感且无权限），
  包装器不管，靠 `validate_remote()` 与本表约束；
- H02 若返回 `No such file or directory`，只能说明**当前挂载根**没有该文件；
  它仍可能存在于 boot.img ramdisk、或由首次启动脚本生成——U-18 不会因此直接解决；
- H16 必须带 `-maxdepth`，否则 `find /system /vendor` 可能跑很久。

### I. 网络

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| I01 | 本机 IP（确认 Wi-Fi ADB 目标） | `"$RO" shell "ip addr"` | `I-network/I01-ip-addr.txt` |
| I02 | 路由/网关 | `"$RO" shell "ip route"` | `I-network/I02-ip-route.txt` |
| I03 | 监听端口（看 5557 与对外服务） | `"$RO" shell "ss -lntu"` | `I-network/I03-listen.txt` |
| I04 | ARP 表 | `"$RO" shell "cat /proc/net/arp"` | `I-network/I04-arp.txt` |
| I05 | Wi-Fi/DHCP 属性 | 从 A02 本地过滤 `wifi|dhcp|net\.` | `I-network/I05-net-props.txt` |
| I06 | 网关连通性（**可选，限 4 包；先把 `{gateway}` 替换为 I02 的实际网关**） | `"$RO" shell "ping -c 4 {gateway}"` | `I-network/I06-ping.txt` |

> I06 只在排查连接问题时执行；不扫网段、不发泛洪、不 ping 外网。
> `ss -p` 需要 root 才能显示进程名，先用 `-lntu`；不要为了 `-p` 去提权。

### J. 性能基线

| ID | 做什么 / 解决什么 | 命令 | 输出 |
|---|---|---|---|
| J01 | 全系统内存 | `"$RO" shell "dumpsys meminfo"` | `J-perf/J01-meminfo.txt` |
| J02 | CPU 使用 | `"$RO" shell "dumpsys cpuinfo"` | `J-perf/J02-cpuinfo.txt` |
| J03 | 近 3 小时进程统计 | `"$RO" shell "dumpsys procstats --hours 3"` | `J-perf/J03-procstats.txt` |
| J04 | Launcher 帧统计（只读，不带 reset） | `"$RO" shell "dumpsys gfxinfo com.sgmw.lingos.launcher"` | `J-perf/J04-gfxinfo.txt` |
| J05 | 电池/唤醒统计（只读） | `"$RO" shell "dumpsys batterystats"` | `J-perf/J05-batterystats.txt` |
| J06 | 单次快照 top（不持续） | `"$RO" shell "top -b -n 1"` | `J-perf/J06-top.txt` |
| J07 | 开机耗时事件 | 从 G03 本地过滤 `boot_progress|boot_completed|sf_stop_bootanim` | `J-perf/J07-boot-events.txt` |

> J04 不带 `reset`；J06 必须 `-n 1`；J05 不带 `--reset`。
> 这些是"基线"，用于以后改主题/应用后的对照，不是当前故障诊断。

---

## 5. 输出目录、元信息与只读证明

### 5.1 目录结构

```
collected/
└── 20261031-1900/                 # RUN = YYYYMMDD-HHMM
    ├── MANIFEST.md                # 人读索引
    ├── index.tsv                  # 机读清单（每条命令一行）
    ├── checksums.sha256           # 所有产出文件校验
    ├── 00-meta/
    │   ├── devices.txt
    │   ├── host.txt               # 本机 OS/磁盘/adb 版本
    │   ├── getprop-before.txt
    │   ├── getprop-after.txt
    │   ├── getprop.diff
    │   ├── ps-before.txt / ps-after.txt / ps.diff
    │   ├── df-before.txt / df-after.txt / df.diff
    │   ├── user-authorized-change.md  # 仅路径 C 用户授权时存在
    │   └── readonly-proof.md      # 只读证明
    ├── A-identity/
    │   └── A02-getprop-all.txt    # A02 全量属性；00-meta 的 before/after 是证明快照
    ├── B-hardware/
    ├── C-processes/
    ├── D-vehicle/
    ├── E-apps/
    │   └── apk/
    ├── F-ota/
    ├── G-logs/
    ├── H-fs/
    ├── I-network/
    └── J-perf/
```

### 5.2 `index.tsv` 字段

制表符分隔，一行一条命令：

```
id  area  command  file  rc  started_at  duration_ms  bytes  sha256  serial  note
```

- `command`：**设备命令原文**（不含本地重定向）；本地派生项写 `local:grep ...`；
- `file`：相对 `$RUN` 的路径；
- `rc`：**必须是数字**。0 成功；1 常见于 grep 无匹配；2 策略拒绝；其他为 adb/设备错误；
- `started_at`：ISO 8601 本地时间；
- `duration_ms`：毫秒；本地派生项为 `0`；
- `serial`：`ANDROID_SERIAL` 或 `devices` 解析值；未连接时为 `-`；
- `note`：固定枚举 `no-match`、`permission-denied`、`refused-by-policy`、
  `skipped: <原因>`、`devices-error`、`-`（正常）。跳过项也写 `rc=0`，
  不把 `SKIP` 写进 rc 列。

### 5.3 `MANIFEST.md` 模板

```markdown
# ADB 采集 MANIFEST — <RUN>

- 采集时间：<start> — <end>
- 设备序列号：<serial>
- 构建指纹：<ro.build.fingerprint>
- 连接方式：USB / Wi-Fi 5557
- 包装器：~/.codewhale/scripts/car/adb_ro.sh（sha256: ...）
- 本地主机：macOS <version>，磁盘余量 <free>
- 只读声明：本次未执行任何写操作；见 readonly-proof.md

## 采集项

| 组 | 条数 | 成功 | 拒绝 | 失败 | 体积 |
|---|---:|---:|---:|---:|---:|
| A 身份 | ... |
...

## 关键发现（采集后填写）

- U-18：...
- U-16：...
- ...

## 未完成/跳过

- B12 截图：包装器未放行 screencap
- E08 全量 APK：磁盘不足，仅拉关键包
```

### 5.4 只读证明

`collect_adb.sh` 在采集前后各抓三类快照（均经包装器）：

```bash
# preflight
"$RO" shell "getprop"  > "$RUN/00-meta/getprop-before.txt"
"$RO" shell "ps -A"    > "$RUN/00-meta/ps-before.txt"
"$RO" shell "df -h"    > "$RUN/00-meta/df-before.txt"
# ... 采集 ...
# postflight
"$RO" shell "getprop"  > "$RUN/00-meta/getprop-after.txt"
"$RO" shell "ps -A"    > "$RUN/00-meta/ps-after.txt"
"$RO" shell "df -h"    > "$RUN/00-meta/df-after.txt"
diff -u ...-before.txt ...-after.txt > ....diff || true
```

`readonly-proof.md` 记录：

- `index.tsv` 中不得出现 §1.4 的任何禁止操作（本地可 grep 审计）；
- `getprop.diff` / `ps.diff` / `df.diff` 的差异，逐条解释
  （系统自身变化允许，但不得出现我们执行过写命令的痕迹）；
- 所有命令的 `command` 字段可审计；
- 不执行 `logcat -c`，因此 G01 的日志时间戳应连续覆盖采集窗口；
- **例外声明**：若走了 §2 路径 B，`adb connect` 是主机侧动作，
  不在 `index.tsv` 的设备命令里；若走了路径 C，`user-authorized-change.md`
  必须存在，并注明该 `setprop` 由用户本人执行。

> 属性在采集期间可能因系统自身变化（时间、电量、信号）而变，
> 这不算我们修改；关键看有没有 `setprop`/`settings` 命令记录。
> 注意：非 root 的 `ps -A` 看不到其他用户的完整命令行，快照差异只是旁证，
> 不是"设备未变"的强证明。

---

## 6. 采集之后的动作

### 6.1 回填矩阵

| 采集组 | 回填文档 | 具体动作 |
|---|---|---|
| A 身份 | `docs/ARCHITECTURE.md` §2、`docs/SERVICES.md` §6 | 核对构建指纹、`ro.*` 属性、ADB 状态 |
| B 硬件 | `docs/ARCHITECTURE.md` §2/§6、`docs/FILESYSTEM.md` | 核对 CPU/内存/分区/设备节点/屏幕 |
| C 进程 | `docs/SERVICES.md` §3/§7 | 把"静态定义"改成"实际运行"（注明采集时间） |
| D 车辆 | `docs/ARCHITECTURE.md` §5.1、新文档 `docs/VEHICLE-SIGNALS.md`（可选） | 记录 VHAL 版本、属性 ID/当前值/权限 |
| E 应用 | `docs/APPS.md` | 补设备实际版本、`/data/app` 更新、包数量差异 |
| F OTA | `docs/OTA-FLOW.md` §7.3、`docs/UNKNOWNS.md` U-09/U-16/U-17 | 用日志回答"谁调谁、字段大小写、仪表链路" |
| G 日志 | `docs/UNKNOWNS.md` U-15/U-16/U-17、`docs/MCU.md` | 提取错误码、ttyS1 行为、FOTA 调用链 |
| H 文件系统 | `docs/FILESYSTEM.md`、`docs/UNKNOWNS.md` U-18 | 补设备实际目录；确认 `/FWUpgradeInit.rc` 当前是否存在（不存在不等于排除） |
| I 网络 | `docs/ARCHITECTURE.md` §6 | 补 IP/端口/对外服务 |
| J 性能 | 新文档 `docs/PERF-BASELINE.md`（可选） | 记录基线，供二次开发对照 |

**回填规则：**

1. 只写"采集到了什么 + 文件路径 + 命令 ID"，不把整段日志粘进 docs；
2. 结论升级要标明证据：`[ADB 20261031-1900/F14]`；
3. 与现有文档冲突时，**保留两者**并注明采集时间/构建版本，不静默覆盖；
4. 仍未解决的，更新 `UNKNOWNS.md` 的状态与"下一步"，不要删除条目。

### 6.2 U-01…U-18 的 ADB 可解性

| 编号 | 主题 | ADB 能做什么 | 预期 |
|---|---|---|---|
| U-01 | UPDF 头校验 | 不能；最多从升级日志看校验失败码 | 仍 🔴 |
| U-02 | BANI 校验 | 不能 | 仍 🔴 |
| U-03 | ROMA 头校验 | 不能 | 仍 🔴 |
| U-04 | BANI 字段 | 不能 | 仍 🟡 |
| U-05 | AWTK 版本 | 不能直接；H17 只能看设备上有没有 `bin2xml`/AWTK 工具 | 大概率仍 🟡 |
| U-06 | mcuapp 编码 | 不能（仪表侧） | 仍 🟡 |
| U-07 | v1_06 入口 | 不能 | 仍 🟡 |
| U-08 | 样式表槽位 | 不能 | 仍 🟡 |
| U-09 | `update_config` 解析 | **部分**：F14 日志、F06/F07/F18 残留、F02 包信息 | 只有发生过升级才可能降级；否则仍 🟡 |
| U-10 | 主固件加载地址 | 不能 | 仍 🟡 |
| U-11 | `.inc` 注册 | 不能 | 仍 🟢 |
| U-12 | 版本号矛盾 | **有限**：只能对齐属性/包版本/日志里的字符串，不能解释三处矛盾来源 | 最多澄清，多半仍 🟡 |
| U-13 | BANI 帧用途 | 不能 | 仍 🟢 |
| U-14 | payload 枚举 | **有限**：update_engine 日志/二进制版本，可能仍无法解释枚举差异 | 可能仍 🟡 |
| U-15 | MCU 刷写协议 | **部分**：F09 `mcu.log`、G04 dmesg、F14 日志 | 传输层已解，协议大概率仍 🟡 |
| U-16 | 仪表包物理链路 | **部分**：F02/F13/F14 + D02 + B14–B16；反编译 SGMWFota 看实现 | 能确认车机侧痕迹，最后一跳仍不可见；最多 🟡 |
| U-17 | 三套 OTA 分工 | **部分**：C/F/G | 可能部分解开 |
| U-18 | `/FWUpgradeInit.rc` | **只能确认当前挂载根是否存在**（H01–H03） | 存在 → 可解决；不存在 → 仍 🔴/🟡（ramdisk/首次生成） |

### 6.3 新问题的登记

采集过程中出现的新疑问，按 `UNKNOWNS.md` 格式追加 U-19、U-20…，
必须写：现象 → 已排除 → 影响 → 建议验证。不要因为没有编号就丢掉。

---

## 7. 数据治理：git、隐私、保留

### 7.1 gitignore

仓库的 `.gitignore` 第 3 行**已经包含 `collected/`**（与 `extracted/`、
`logs/` 并列），无需再加。第一次采集前只需确认它仍在：

```
extracted/
logs/
collected/
```

理由：APK（~3 GB）、logcat/dumpsys（几十到几百 MB）、截图、
`build.prop` 等都不适合入库；且可能含 VIN/位置/账号。

**可以入库的：**

- 本计划 `docs/ADB-COLLECTION-PLAN.md`；
- 采集脚本 `scripts/collect_adb.sh`；
- 采集后**人工提炼**的小结论（写进 `docs/*.md`，不含原始大文件）；
- 必要的证据摘录：< 100 KB、已脱敏、放在 `docs/evidence/` 并注明来源命令 ID。

**绝不入库：**

- `collected/**` 原始输出；
- APK、odex/vdex、镜像、固件；
- 含 VIN、车牌、位置、账号、Wi-Fi MAC、通讯录的日志；
- `dumpsys car_service` 原始 dump（可能含 VIN/位置）。

### 7.2 隐私与脱敏

对外/入库前替换：

- VIN（17 位）→ `<VIN>`
- 车牌/昵称/账号 → `<REDACTED>`
- Wi-Fi MAC / BSSID → `<MAC>`
- 精确经纬度 → `<GEO>`
- 设备序列号 → 保留后 4 位（`****1234`）

原始文件保留在 `collected/`，不修改；脱敏只作用于派生文档。

### 7.3 保留策略

- `collected/<RUN>/` 视为**不可变原始证据**：采集后不再编辑；
- 后续分析写 `collected/<RUN>/analysis/` 或 `docs/`；
- 用 `checksums.sha256` 校验完整性；
- 删除策略由用户决定；本项目不自动删除。

---

## 8. 执行顺序与停止条件

### 8.1 阶段

| 阶段 | 内容 | 预计 |
|---|---|---|
| 0 | 本地准备：读包装器、确认 `screencap` 缺口、确认 `.gitignore` 已有 `collected/`、检查磁盘、运行 `scripts/collect_adb.sh --self-test`、确认连接路径（§2.4） | 10 min |
| 1 | 连接 + A/B/C + 采集前快照 | 10 min |
| 2 | F（OTA）+ D（VHAL）+ G（日志）——最高价值 | 20 min |
| 3 | E（APK 全量，按优先级） | 30–60 min |
| 4 | H（文件系统）+ I（网络）+ J（性能） | 15 min |
| 5 | 后处理：index/MANIFEST/checksums/回填 docs/更新 `PROGRESS.md`/本地 commit（不 push） | 20 min |

### 8.2 停止条件（触发即停，写 `BLOCKED.md` 或记录后等指令）

- `scripts/collect_adb.sh --self-test` 不通过；
- `adb_ro.sh devices` 看不到设备，且用户未选择连接路径；
- Wi-Fi ADB 未开，用户未授权任何开启方式；
- 本地磁盘余量 < 5 GB；
- 任一命令 rc=2 且无法用只读形式替代（不要尝试绕过）；
- 设备出现异常负载/断连/重启迹象；
- 需要在设备上写文件、改属性、清日志、提权——**一律停**；
- 单步超过 15 分钟没有新产出（按任务书规则）。

### 8.3 采集顺序的两个反直觉点

1. **先抓日志，后拉 APK**：logcat 会被后续操作覆盖/轮转，
   APK 不会跑；G 组应在 E 组之前。
2. **先抓 `/otadata` 与 FOTA 日志，再做任何可能触发 OTA 的操作**：
   我们不会主动触发 OTA，但用户可能在采集期间操作车机；
   早抓可保留现场。

---

## 9. ADB 采集做不到的（诚实边界）

1. **到不了仪表**：AMT630HV100 / FreeRTOS 是独立单元，ADB 只到 Android。
   仪表串口日志、AWTK 运行时、`mcuapp` 行为都拿不到。
2. **到不了整车 MCU 内部**：S32K 的 bootloader 协议、MCU 内部状态不可见；
   `/dev/ttyS1` 只能看到内核/用户态日志，看不到线上字节
   （除非有驱动调试开关，而开它属于改状态）。
3. **CAN 可观察、但不可解释**：`docs/ARCHITECTURE.md` 记录了
   `/dev/cis_can_mpu` → libxrpc → VHAL 的链路，所以车机侧**并非完全看不到 CAN**；
   但只读 shell 不能安全读取原始字符设备（不在白名单、可能阻塞/巨量），
   VHAL 属性也只有在 `car_service` 提供 `list-properties` 时才能枚举。
   即使拿到信号值，没有 DBC 也无法解释语义；ADB 不提供 DBC。
4. **拿不到 UPDF/BANI/ROMA 校验算法**：这些在固件/打包器里，
   ADB 只能看到"升级成功/失败"的结果。
5. **可能连不上**：不改属性时，Wi-Fi ADB 可能根本没开；
   USB 口可能是 charge-only 或未授权。此时只能由用户操作，不能绕过。
6. **`/data` 访问受限**：非 root shell 读不到 `/data/data`、`/data/system`、
   `/data/tombstones`；`dumpsys dropbox` 是有限替代。
7. **`dumpsys` 格式随版本变化**：Android 9 的 `car_service` dump 字段
   与新版不同；没有的属性不要硬猜。
8. **日志可能已丢**：缓冲区有限，早前的 OTA/仪表升级日志可能已被轮转；
   ADB 无法恢复已清空的日志（也不应尝试）。
9. **截图受包装器限制**：未修白名单前无法 `screencap`；
   即使修好，也只能截 Android 屏，截不到仪表屏。
10. **不能证明"车机没被改"**：我们只能证明**本次采集命令**里没有写操作；
    系统自身、其他进程、用户操作仍可能改变状态。只读证明是"命令审计"，
    不是"设备冻结"。
11. **包装器不是完整沙箱**：`pull` 不校验源路径，`service call`/`cmd set-*`
    等能通过首词白名单；本计划依赖 `collect_adb.sh` 的第二道门与人工纪律。
12. **`adb connect` 是主机侧例外**：包装器没有 `connect` 动作；
    我们只在 §2 路径 B 使用它，并把它与设备采集命令分开记录。

---

## 10. 附录

### 10.1 命令速查（全部经包装器）

```bash
RO=~/.codewhale/scripts/car/adb_ro.sh
RUN=collected/$(date +%Y%m%d-%H%M)

# 连接确认
"$RO" devices

# 身份
"$RO" shell "getprop" > "$RUN/A-identity/A02-getprop-all.txt"
"$RO" shell "id"
"$RO" shell "cat /sys/fs/selinux/enforce"

# 硬件
"$RO" shell "cat /proc/cpuinfo"
"$RO" shell "df -h"
"$RO" shell "ls -l /dev/cis_can_mpu /dev/cis_mcu_mpu /dev/ttyS1"

# 服务
"$RO" shell "ps -A"
"$RO" shell "dumpsys activity services"
"$RO" shell "getprop | grep init.svc"

# 车辆
"$RO" shell "lshal | grep -i vehicle"
"$RO" shell "dumpsys car_service"

# OTA
"$RO" shell "dumpsys package com.sgmw.lingos.fota"
"$RO" shell "ls -la /otadata"
"$RO" shell "cat /cache/recovery/mcu.log"

# 日志
"$RO" shell "logcat -d -b all -v threadtime"
"$RO" shell "dmesg"

# 文件
"$RO" pull /vendor/etc/init "$RUN/H-fs/vendor-etc-init"
"$RO" pull /vendor/build.prop "$RUN/H-fs/vendor-build.prop"

# 网络
"$RO" shell "ip addr"
"$RO" shell "ss -lntu"
```

> 占位符一律用 `{...}`（如 `{ID}`、`{gateway}`、`{F07 路径}`），执行前替换；
> 不要用 `<...>`——`>` 会命中包装器黑名单。
> 先跑 `scripts/collect_adb.sh --self-test`，再跑无参数 dry-run 核对全部命令。

### 10.2 U 映射速查

| 采集组 | 逐项映射 | 直接相关 U |
|---|---|---|
| A | A02/A10a–d/A11 版本与调试属性；A08/A09 采集可行性 | U-12（版本字符串）、U-18（背景） |
| B | B04/B05 分区；B06–B08 MCU/CAN 节点；B14–B16 USB/设备树 | ARCHITECTURE 复核；**U-16 旁证** |
| C | C01/C04/C05 进程与 HAL；C03 Binder | U-17、SERVICES 复核 |
| D | D01/D02/D09 VHAL 服务与 dump；D03/D04 能力；D08 单属性 | 后续功能开发；**U-16/U-17 车机侧证据** |
| E | E01/E02/E02b 包数与文件数；E03/E04/E05 关键包；E08 FOTA APK | APPS 补全；**U-09/U-16 反编译素材** |
| F | F02–F04/F20/F21 OTA 组件；F06/F07/F18/F19 包里残留；F05/F10 版本；F12–F14 仪表痕迹 | **U-09、U-12、U-16、U-17** |
| G | G01–G08 日志/崩溃；G03 开机事件 | U-15、U-16、U-17 |
| H | H01–H03 `FWUpgradeInit.rc`；H05/H06/H10/H11 init/VINTF；H17 工具 | **U-18（仅确认存在性）**、SERVICES/FILESYSTEM 复核、U-05 |
| I | I01–I05 连接与暴露面；I06 可选连通性 | 连接排障 |
| J | J01–J07 性能/开机基线 | 二次开发对照 |

### 10.3 禁止操作速查

```
logcat -c / --clear / -b main -c / -b all -c / -G / -f / -r
dumpsys batterystats --reset / dropbox --clear / procstats --reset
dumpsys gfxinfo <pkg> reset
bugreport
screencap <file>
持续 top / ping 泛洪
dmesg -c / -n / -D / -E
date -s
sed -i / sort -o / awk 'system(...)' / awk 'print > ...'
find -delete / -exec / -execdir / -ok / -fprint
wm size WxH / wm density N / wm overscan
ip link set / ip addr add|del / ip route add|del
ifconfig up|down
service call
cmd <svc> set-* / add-* / remove-*
pm install|uninstall|clear|disable|enable|grant|revoke|compile|trim-caches
setprop / settings put|delete|reset
su / su -c / adb root / adb remount / adb reboot / adb install / adb push
cat /dev/block/*
pull /data/system/* /data/misc/* /data/data/* /dev/block/*
rm / mv / cp / dd / mount -o rw / reboot
```

### 10.4 变更记录

| 日期 | 变更 |
|---|---|
| 2026-10-31 | 初版：A–J 采集矩阵、连接分叉、输出规范、回填矩阵、边界 |
| 2026-10-31 | 审查修订：修正 5557 触发条件（仅 `setprop`，`settings put` 无效）；拆分主机侧/设备侧探测；补 `pull`/`exec-out`/`service call` 缺口；对齐脚本 ID（A10a–d、B14–16、D08/D09、E02b/E08-list、F08b–d/F15–F21、H01–H17）；修正 94=67+26+1、关键包约 390 MB、H05/H06 约 836 KB；降低 U-05/U-09/U-12/U-14/U-16/U-18 预期；修正 CAN 边界表述；修正 `.gitignore` 已有 `collected/`；补 `--self-test` |
