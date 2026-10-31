# 未解问题清单（UNKNOWNS）

> 规则：凡是没有命令输出直接支撑的结论，一律记在这里，不在其他文档里装作已知。
> 每条给出：现象 → 已排除项 → 影响 → 建议的验证方法。
> 与各阶段文档交叉引用；标 `[推测]` 的内容表示已有间接证据但仍未证实。

状态图例：🔴 阻塞重打包 ｜ 🟡 影响理解但不阻塞解析 ｜ 🟢 已有临时工作方案

---

## U-01 🔴 UPDF 头部 0x0C 校验算法

**现象**：`update.bin` 头 0x0C 处 4 字节在 v1_06 / v1_09 分别为
`0x4B987670` / `0x09D1B4BD`，随内容变化，但算法未知。

**已排除**（`logs/P1-updf-checksum2.log`、`P1-updf-checksum-bani.log`）：
crc32（多种起始偏移、校验域置零/不置零、全文件/仅负载）、adler32、
字节累加、u32 累加、u32 异或、头内字段求和。

**影响**：**这是自制 UPDF 包能否被车机接受的第一道门。** 若车端校验该字段，
重打包必须复现算法，否则整个"改资源 → 重封装 → 刷写"链路断在第一环。

**建议验证**：
1. 在 0x40000 主固件块里搜索 UPDF 解析代码（明文 ARM），定位读取 0x0C 的分支；
2. 对两个固件在同一 ROMA 文件上换一个字节，观察头部/块内校验字段如何变化
   （需能触发车端打包工具，或找到 PC 端打包器）。

---

## U-02 🔴 BANI 块 +0x24 校验算法

**现象**：`0x3D7726A0`（v1_06，81 帧）/ `0x84DC4C69`（v1_09，90 帧）。

**已排除**：crc32（对 0x00–0x24、0x38–块尾、整块）、字节和。

**影响**：改开机/升级图后需重算该字段，否则 BANI 可能被判坏。

**建议验证**：同 U-01；另可试 32 位和 / 带初值 CRC / 厂商私有哈希，
用两版同长度片段（如都是 1280×480 的同名帧）做差分。

---

## U-03 🔴 ROMA 头 +0x0C 校验算法

**现象**：`0xE240ABFD`（558 文件）/ `0x9E722851`（846 文件）。

**已排除**：crc32（对条目表、对数据区、对整块、置零）、adler32、累加、异或。

**影响**：**重打包 ROMA 的关键。** 只改一张 PNG 也要重算。

**建议验证**：优先找主固件里的 ROMA 挂载代码（字符串 `assets_manager.c`、
`ui_loader_bin` 附近），反汇编看校验函数；或用两版中**共有且未变**的文件
构造"只换一个字节"的对照，若无法构造则只能靠反汇编。

---

## U-04 🟡 BANI 头 +0x18 / +0x30 字段语义

**现象**：+0x18 恒为 `0x1E`(30)；+0x30 为 `0x1800`(v1_06) / `0x0F38`(v1_09)，
与帧数、大小都不成简单关系。

**已排除**：帧数、宽、高、块大小、JPEG 总数。

**影响**：低。不影响解包/看图，只影响能否原样重打包。

**建议**：找 BANI 播放代码；`0x1E` 可能是帧率 30fps 或位深；+0x30 可能是
首帧偏移或校验相关的种值。

---

## U-05 🟡 AWTK 精确版本号

**现象**：主固件（0x40000 块）里**没有任何 AWTK 版本字符串**；
`1.2.8` / `1.6.37` 分别是 zlib 与 libpng 的版本，与 AWTK 无关。

**现有证据**：源码路径含 `awtk/src/ui_loader/ui_loader_xml.c`、
`assets_manager_preload`、`ASSET_TYPE_STYLE`、`self_layouter_menu.c`、
`canvas_offline.inc`、`mem_pool.h`，且带 `WITH_VGCANVAS`/Nanovg 迹象
→ 1.5 之后的分支 `[推测]`，候选 1.5.x–1.8.x。

**影响**：直接决定能否复用官方 `bin2xml` / `xml_to_bin`。
属性覆盖率随版本变化，版本错配会**静默丢属性**。

**建议验证**：用候选版本各构建一次 `bin2xml`，对本固件的
`home_window.bin` 做往返转换，比较字节一致性与属性覆盖；选能 100% 覆盖者。
（注：官方工具链需联网拉取，本任务禁止访问 GitHub，需监督者提供离线包。）

---

## U-06 🟡 mcuapp.bin 代码区编码

**现象**：0x10000 起 128 KB 代码区**无法按 ARM/Thumb 正常解码**：
- Thumb(LE) 105 条后失步；ARM(LE) 3 条；ARM(BE)/Thumb(BE) 60/99 条；
- `push` 前导字节密度异常（Thumb `0xB5` 仅 50 处、ARM `2D E9` 0 处）；
- 无 gzip/bzip2/xz/lz4/zstd 魔数，zlib/lz4 试解均失败；
- 非字节序问题、非简单 XOR、非位反转/半字节交换。

**结论 `[推测]`**：厂商自定义编码/加密，或需 GDC 烧录工具预处理。
头部与字符串保持明文，因为引导阶段要直接读。

**影响**：无法反编译 mcuapp，无法改 MCU 侧行为；**不影响** HMI（HMI 在
`update.bin` 0x40000 块，是明文 ARM + FreeRTOS + AWTK）。

**建议**：v1_06 / v1_09 同偏移做差分；对已知明文常量（如身份串周边）倒推
置换表；检查是否按固定块（如 0x1000）做了滚动密钥。

---

## U-07 🟡 v1_06 mcuapp 复位入口超出文件尾

**现象**：v1_06 word1 = `0x00034FE8`，文件大小 `0x334D0`，超出 `0x1B18`；
v1_09 的 `0x1A5A8` 在文件内正常。

**可能**：文件尾部被裁、该字段非简单偏移、或镜像运行地址带偏移 `[推测]`。

**影响**：低（不涉及 HMI）。但说明 v1_06 的 mcuapp 可能不完整。

**建议**：找同批次的 F410S 原始镜像比对；或从升级包外层的长度字段核对。

---

## U-08 🟡 AWTK 样式表尾部 32 字节 "window" 槽位

**现象**：`default.bin` 条目表 187 条有效条目（0x50–0x495C，每条 100 字节），
0x495C 处还有一个槽位：type 为空、状态 `"normal"`、风格 `"default"`、
data_offset 指向 0x497C 那条**未被 187 条引用**的记录
（全局默认：bg #F4F4F4 / border #C2C2C2 / text #444444 / radius 4）。

**推测**：这是"控件类型为空"的兜底样式（default style），187 条为具体类型。
未能确认它是否会被 AWTK 在运行期查找。

**影响**：改样式时若漏掉这条，未显式指定类型的控件外观会不一致。

**建议**：交叉验证 AWTK 源码 `style_factory` 的查找逻辑（需 U-05 解决后）。

---

## U-09 🟡 `TimeNeeded` / `ICsystem` 车端实际解析行为

**现象**：三份 `update_config.txt` 中 `仪表盘V1.09/` 一份写成
`ICsystem`（小写 s）与 `TimeNeeded`（大写 T），另两份为
`ICSystem` / `timeNeeded`。JSON 键名大小写敏感。

**影响**：若车端精确匹配，这一份包的 ECU 匹配会失败，或超时配置被忽略；
这可能是该包在现场"不生效"的真实原因之一 `[推测]`。

**建议**：抓车端 OTA 服务日志，或反编译车端 OTA APK/守护进程；本任务当前
无该软件 → 无法验证。

---

## U-10 🟡 主固件块的加载地址与入口

**现象**：头部 0x1C=0x40000、0x20=块大小，块首指令 `ldr pc,[pc,#0x30]`
（`0xE59FF030`）。但**加载地址**未在头里直接给出。

**推测**：块在 Flash 中的运行地址可能为 0x0（即 UPDF 头被当作 ROM 起点），
`ldr pc,[pc,#0x30]` 跳到 0x40038 处的向量表或跳转表。

**影响**：只影响反汇编时的地址对齐；不影响静态字符串/资源提取。

**建议**：读 `0x40038` 处的 4 字节目标地址，或找 BSP 的链接脚本。

---

## U-11 🟢 ROMA 里的 `.inc` 资源注册文件

**现象**：`assets/__assets_default.inc` 两版**完全相同**（649 字节），
即便是 558 → 846 文件的大改也没变。

**推测**：它是 AWTK assets 的通用模板/占位，不随资源清单变化 `[推测]`。

**影响**：低。新增资源时可能**不需要**改它；但若 AWTK 按它做预加载清单，
新增资源不会被预载（只影响启动速度）。

**建议**：用 AWTK 的 assets 生成器对照；或在 U-05 解决后看
`assets_manager_preload` 的调用点。

---

## U-12 🟢 版本号矛盾的"哪个才是真版本"

**现象**：目录名、`instrument_versions.txt`、`update_config.txt` 三套版本号
互相矛盾（详见 `docs/OTA-FLOW.md` §3），且 `仪表盘3.0.14ota版本/` 的
`md5.txt` 与 zip 实际 md5 不匹配。

**已查明**：矛盾的根因是**两个硬件变体**（F410S / F411S，UPDF 头
`HV10410S` / `HV10411S`，mcuapp 明文机型串），不是新旧软件关系。

**仍未解**：F411S 包为何被标成 `V1.06`、F410S 包为何被标成 `V1.09`，
以及 `V3.0.14` 是否对应某个真实的软件分支名。**任务书要求原样记录，
不修正**，故仅在此登记。

**建议**：向监督者索取供应商出包记录/ECU 版本矩阵。

---

## U-13 🟢 BANI 的 JPEG 帧用途

**现象**：81/90 张 1280×480 JFIF JPEG，按顺序排列。

**推测**：开机动画或升级过程动画帧 `[推测]`，尚无代码证据。

**影响**：低。

**建议**：把帧按序号拼成 GIF/序列看一眼内容即可确认（像素级内容不在
现有文档范围内）。

---

## U-14 🟡 payload.bin 操作类型枚举与 AOSP 不一致

**现象**：本包 `InstallOperation.Type=8` 的块首字节是 `FD 37 7A 58 5A`（xz），
而 AOSP `update_metadata.proto` 定义 `REPLACE_XZ=6`、`DISCARD=8`。
`REPLACE(0)`/`REPLACE_BZ(1)` 与 AOSP 一致。

**影响**：按 AOSP 枚举解析会丢失全部压缩数据；已按实测语义处理，
13 个分区 SHA-256 全部重建成功（见 `docs/PARTITIONS.md` §4–§5）。

**未解**：为什么是 8？是 MTK/PATEO 私有 proto 版本，还是打包器 bug？
不影响解包，但**自制 payload 时必须按同一枚举生成**。

**建议**：找 MTK 的 `update_engine` 源码或 `payload_generator` 版本。

---

## U-15 🟡 TICE MCU 的刷写传输与校验

**现象**：`fsl_app.s19` 是标准 S-record（校验和自校验），但
`TICEmcu_*.bin` 外层还套了 ZIP + `Manifest_SYS.xml`（版本/平台/isfull）。

**已查明（P3，传输与编排层）**：

- 运输通道是 **UART `/dev/ttyS1`**：`/system/bin/upgrade_mcu` 含
  `/dev/ttyS1`、`mcu_upgrade_request/sync/start/finish`、`/cache/recovery/mcu.log`。
- 编排脚本 `/system/bin/update_mcu.sh`：
  `persist.pateo.mcu_update.path` → 解压到 `/otadata` → 读 `sw_version`
  与 `/sys/class/misc/cis_mcu_mpu/sw_version` 比较 → 校验 md5 →
  `logwrapper upgrade_mcu -p -a fsl_app.s19` → `setprop vendor.update_mcu.completed 1`
  → `reboot`。
- 触发：`/vendor/etc/init/init.pateo.rc` 的
  `on property:vendor.update_mcu.start=1 → start update_mcu`。
- 上层：`SGMWFota`（`com.sgmw.lingos.fota`）的 `SocMcuAgent`/`McuHandler`
  写 `persist.pateo.mcu_update.path` 并置 `vendor.update_mcu.start`，
  监听 `vendor.update_mcu.completed` 的多种错误码。

**仍未解**：`upgrade_mcu` 与 MCU bootloader 的**帧协议**（握手、分包大小、
超时、擦除/写入命令、S19 记录如何映射）；`Manifest_SYS.xml` 由谁解析
（车上证据指向 FOTA 的上层校验，不是 MCU 侧）。

**影响**：能解释现有升级流程，但无法自制 MCU 包/独立刷写工具；
失败无回滚（只置 `update_fail`）。

**建议**：反汇编 `upgrade_mcu`（明文 ARM/ARM64 二进制），抓 `/dev/ttyS1`
波形；或找 PATEO 的刷写工具。

---

## U-16 🟡 仪表升级包如何到达仪表

**现象**：`SGMWFota.apk` 内含 `Instrument screen installation`、
`The meter is at the upgrade node`、`Waiting Meter getSoftwareVersion`
等字符串，说明该 FOTA 客户端**具备仪表升级能力**。但仪表是独立的
AMT630HV100 单元，不在 Android 的 A/B 分区里。

**已排除/已确认**：

- 不是 `update_engine`：payload 的 13 个分区里没有仪表分区。
- 不是 `update_mcu.sh`：它只刷整车 S32K（`fsl_app.s19`），与仪表 mcuapp 不同。
- 车端只有间接字符串，没有可见的物理链路代码（CAN 诊断？UART？USB？）。

**影响**：可以判定"FOTA 负责分发仪表包"，但无法端到端复现仪表刷写；
也解释了为什么 P1 的仪表包只能静态分析。

**建议**：反编译 `SGMWFota.apk` 的 `Instrument*` 类，看它调用的是
vehicle HAL 属性、CAN 诊断（`CANDIAG`）、还是某个 `/dev` 节点；
在实车上抓 `logcat -s Fota`。

---

## U-17 🟡 SGMWFota / SGMWCarota / update_engine 的职责边界

**现象**：三个 OTA 相关组件同时存在：

- `SGMWFota`（`com.sgmw.lingos.fota`）：`SocMcuAgent`、`McuHandler`、
  `DisplayAgent`/`DisplayOp`、`AutoIviAgent`，处理 soc/mcu/display/autoivi/instrument；
- `SGMWCarota`（`com.carota.sgmw`）：SOTA（软件包/应用），protobuf + `AgentService`；
- AOSP `update_engine` + `SystemUpdater`：A/B `payload.bin`。

**已确认**：`TICE_*.zip` 的 `update_config.txt` 用 `soc`/`mcu` 键，
`soc` 对应 `soc_update.zip → payload.bin`，由 `update_engine` 落地；
`mcu` 对应 `update_mcu.sh`。SOTA 走 Carota。

**仍未解**：三者由谁统一编排（是否有第四个调度器）、失败时如何互相通知、
`sys.iov.sv.ota.completed` 由谁最终置位。字符串层面看不到明确的主控。

**影响**：不影响静态解析；影响"自制升级包应该喂给哪个入口"的判断。

**建议**：抓 OTA 全流程 logcat（`Fota`/`Carota`/`update_engine`/`SystemUpdater`）。

---

## U-18 🟡 `/FWUpgradeInit.rc` 缺失

**现象**：`/vendor/etc/init/hw/init.mt6771.rc` 第 7 行 `import /FWUpgradeInit.rc`，
但 `system.img` 与 `vendor.img` 根目录都没有该文件（`grep` 文件列表为空）。

**可能**：由 OTA/工厂工具首次启动生成；在 `boot.img` ramdisk 根；
或该机型配置残留。本次未遍历 ramdisk，无法排除第二种。

**影响**：若它定义了升级相关服务/触发器，则相关能力在本包中不可见；
但现有 `update_mcu.sh` / `update_lcd.sh` 链路完整，不阻塞主流程。

**建议**：解包 `boot.img` 的 ramdisk 查根目录；或实车 `ls /`。

---

## 汇总

| 编号 | 主题 | 状态 | 是否阻塞重打包 |
|---|---|---|---|
| U-01 | UPDF 头校验 | 🔴 | 是 |
| U-02 | BANI 校验 | 🔴 | 是（改 BANI 时） |
| U-03 | ROMA 头校验 | 🔴 | 是 |
| U-04 | BANI 头字段 | 🟡 | 是（需原样保留） |
| U-05 | AWTK 版本 | 🟡 | 是（决定 bin2xml 可用性） |
| U-06 | mcuapp 编码 | 🟡 | 否（HMI 不受影响） |
| U-07 | v1_06 复位入口 | 🟡 | 否 |
| U-08 | 样式表 window 槽 | 🟡 | 否 |
| U-09 | update_config 大小写 | 🟡 | 是（车端匹配） |
| U-10 | 主固件加载地址 | 🟡 | 否 |
| U-11 | `.inc` 注册文件 | 🟢 | 否 |
| U-12 | 版本号矛盾 | 🟢 | 否 |
| U-13 | BANI 帧用途 | 🟢 | 否 |
| U-14 | payload 类型枚举 | 🟡 | 是（自制 payload 时） |
| U-15 | MCU 刷写传输 | 🟡（编排已解，协议未解） | 是（自制 MCU 包时） |
| U-16 | 仪表包物理链路 | 🟡 | 否（但阻塞自制仪表包端到端验证） |
| U-17 | FOTA/Carota/update_engine 边界 | 🟡 | 否 |
| U-18 | `/FWUpgradeInit.rc` 缺失 | 🟡 | 否 |
