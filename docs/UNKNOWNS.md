# 未解问题清单（UNKNOWNS）

> 规则：凡是没有命令输出直接支撑的结论，一律记在这里，不在其他文档里装作已知。
> 每条给出：现象 → 已排除项 → 影响 → 建议的验证方法。
> 与各阶段文档交叉引用；标 `[推测]` 的内容表示已有间接证据但仍未证实。

状态图例：🔴 阻塞重打包 ｜ 🟡 影响理解但不阻塞解析 ｜ 🟢 已有临时工作方案

---

## U-01 ✅ 已解 —— UPDF 头部 0x0C 校验算法 = CRC-32/MPEG-2

**现象**：`update.bin` 头 0x0C 处 4 字节在 v1_06 / v1_09 分别为
`0x4B987670` / `0x09D1B4BD`，随内容变化，但算法未知。

**已排除**（`logs/P1-updf-checksum2.log`、`P1-updf-checksum-bani.log`）：
crc32（多种起始偏移、校验域置零/不置零、全文件/仅负载）、adler32、
字节累加、u32 累加、u32 异或、头内字段求和。

**影响**：**这是自制 UPDF 包能否被车机接受的第一道门。** 若车端校验该字段，
重打包必须复现算法，否则整个"改资源 → 重封装 → 刷写"链路断在第一环。

**已解（T9，2026-11-01）**：

- 算法：**CRC-32/MPEG-2**，poly `0x04C11DB7`（非反射 / MSB-first），
  init `0xFFFFFFFF`，xorout `0x00000000`，refin/refout 均 false
- 查表法：256 × u32，表基址 = 固件 vaddr `0x2023D818`
- 校验域：**整个 update.bin**（含 0xFF 填充、BANI、ROMA），自身 `+0x0C..+0x0F` 置零
- 验证：v1_06 `0x4B987670`、v1_09 `0x09D1B4BD`、v3_0_14 `0x4B987670` 全部 PASS
- 工具：`scripts/updf_checksum.py --fix`，实测往返通过
- 详见 `docs/analysis/T9-checksum.md`

---

## U-02 ✅ 已解 —— BANI 块 +0x24 校验 = CRC-32/MPEG-2（与 U-01/U-03 同算法）

**现象**：`0x3D7726A0`（v1_06，81 帧）/ `0x84DC4C69`（v1_09，90 帧）。

**已排除**：crc32（对 0x00–0x24、0x38–块尾、整块）、字节和。

**影响**：改开机/升级图后需重算该字段，否则 BANI 可能被判坏。

**已解（T12，2026-11-01）**：

- 与 UPDF/ROMA **完全相同的参数**（poly `0x04C11DB7` 非反射、init `0xFFFFFFFF`、xorout 0）
- 校验域：**整个 BANI 块**（`0x3C0000` 起，长度取 BANI 头 `+0x20`，与 UPDF 条目 size 相同），
  自身 4 字节 `+0x24` 先置零
- 验证：v1_06 `0x3D7726A0`、v1_09 `0x84DC4C69`、v3_0_14 `0x3D7726A0` 全部 PASS
- **嵌套关系**：BANI 与 ROMA 是兄弟块（互不包含）。改 BANI 只会让 BANI 与 UPDF 失配，
  ROMA 不受影响；修复顺序统一为 **BANI → ROMA → UPDF**，由内到外。
- 工具：`scripts/updf_checksum.py --bani / --all / --fix --all`，端到端实测通过
- 详见 `docs/analysis/T12-bani-checksum.md`

---

## U-03 ✅ 已解 —— ROMA 头 +0x0C 校验算法 = CRC-32/MPEG-2（与 U-01 同算法）

**现象**：`0xE240ABFD`（558 文件）/ `0x9E722851`（846 文件）。

**已排除**：crc32（对条目表、对数据区、对整块、置零）、adler32、累加、异或。

**影响**：**重打包 ROMA 的关键。** 只改一张 PNG 也要重算。

**已解（T9，2026-11-01）**：

- 与 U-01 **完全相同的算法与参数**（CRC-32/MPEG-2）
- 校验域：**整个 ROMA 块**（`ROMA_offset` 起，长度取 ROMA 头 `+0x08`），自身置零
- 验证：v1_06 `0xE240ABFD`、v1_09 `0x9E722851`、v3_0_14 `0xE240ABFD` 全部 PASS
- **嵌套关系**：改 ROMA 内任何字节必须「先修 ROMA 头 → 再修 UPDF 头」，
  顺序反了 UPDF 必失配。`--fix` 已按此实现。
- 详见 `docs/analysis/T9-checksum.md`

---

## U-04 🟡 BANI 头 +0x18 / +0x30 字段语义（+0x30 已解，+0x18 仍为推测）

**现象**：+0x18 恒为 `0x1E`(30)；+0x30 为 `0x1800`(v1_06) / `0x0F38`(v1_09)，
与帧数、大小都不成简单关系。

**已排除**：帧数、宽、高、块大小、JPEG 总数。

**影响**：低。不影响解包/看图，只影响能否原样重打包。

**T12 更新（2026-11-01）**：

- ✅ **+0x30 已确定 = 首帧跨度**。每帧 SOI 前 8 字节处有一个 u32，值 = 本帧到下一帧的距离
  （`S_k + v_k = S_{k+1}`，链式校验 v1_06 80/80、v1_09 89/89 全一致）。
  首帧的该字段正好落在头部 `+0x30`：`0x38 + 0x30` 等于第二个 JPEG 的 SOI。
- 🟡 **+0x18 = 30 仍为推测（帧率）**。90 帧 ÷ 30fps = 3 s 动画是最合理解释，
  但未在固件里找到读取该字段的代码，也可能是刷新率/位深/固定常量。
- 另：+0x0C = 帧数（实测等于块内 JPEG SOI 个数 81/90），+0x10/+0x14 = 1280×480。
- 详见 `docs/analysis/T12-bani-checksum.md`

---

## U-05 ✅ 已解 —— AWTK 版本 = 1.7–1.8 区间（格式已由上游源码确认）

**现象**：主固件（0x40000 块）里**没有任何 AWTK 版本字符串**；
`1.2.8` / `1.6.37` 分别是 zlib 与 libpng 的版本，与 AWTK 无关。

**当时的推理（已作废，保留以示过程）**：源码路径含 `awtk/src/ui_loader/ui_loader_xml.c`、
`assets_manager_preload`、`ASSET_TYPE_STYLE`、`self_layouter_menu.c`、
`canvas_offline.inc`、`mem_pool.h`，且带 `WITH_VGCANVAS`/Nanovg 迹象
→ 曾推断"1.5 之后的分支"，候选 1.5.x–1.8.x。
> **T11 更正**：这条 1.5.x 候选已被推翻。用 45 条源码路径 + 2,599 个
> `函数@行号` 断言点定论为 **1.7–1.8 区间**（主推 1.8.x）。
> 见 `docs/analysis/T11-awtk-version.md`。

**影响**：直接决定能否复用官方 `bin2xml` / `xml_to_bin`。
属性覆盖率随版本变化，版本错配会**静默丢属性**。

**建议验证**：用候选版本各构建一次 `bin2xml`，对本固件的
`home_window.bin` 做往返转换，比较字节一致性与属性覆盖；选能 100% 覆盖者。
（注：官方工具链需联网拉取，本任务禁止访问 GitHub，需监督者提供离线包。）

**已解（T11 + T11b，2026-11-01）**：

- AWTK 上游**用分支而非 tag**标记版本（`refs/heads/1.7`、`1.7.1`、`1.8`），
  没有可比对的 patch tag
- 三个分支在关键点完全一致：`UI_DATA_MAGIC = 0x11221212`、
  `line_parser_init` 8 参、`build_asset_dir_one_theme` 6 参、函数签名匹配率 106–107/108
- **决定性验证**：上游 `widget_desc_t` = `char type[32] + rect_t(4×int32) = 48 字节`，
  与 T1 逆向的「char[32] + u32×4」逐字节吻合；读取流程也与
  `ui_loader_default.c` 完全一致
- **结论：1.7–1.8 区间，格式层面无差异，精确 patch 号无需确定**
- 权威参考：`src/base/ui_builder.h`、`src/ui_loader/ui_loader_default.c`、
  `src/ui_binary_writer.c`、`src/ui_xml_writer.c`
- 详见 `docs/analysis/T11b-upstream-verify.md`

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

**T22 补充（2026-11-01）**：mcuapp.bin 的结构已查明为
`front[0:0x200] + 头部[0x200:0x210] + back[0x210:EOF]`，且 front/back 的
CRC-32 两版全部 PASS。**back 占文件 99.8%，就是 T8 统计过的同一批字节**——
所以 front/back 切分不改变"不可解码"的结论，U-06 维持原状。
详见 `docs/analysis/T22-mcuapp-frontback.md`。

---

## U-07 ✅ 已解 —— 不是截断，是链接基址（T22）

**现象**：v1_06 word1 = `0x00034FE8`，文件大小 `0x334D0`，超出 `0x1B18`；
v1_09 的 `0x1A5A8` 在文件内正常。

**已解（T22，2026-11-01）**：

- mcuapp.bin 自带 front/back 结构：`front[0:0x200] + 16B 头[0x200:0x210] + back[0x210:EOF]`，
  头里记录 `backfilesize / backfilecrc / frontfilesize(=0x208) / frontfilecrc`，
  **两版本 CRC-32（zlib 同款）全部 PASS** → 文件按自身格式是**完整**的，**不存在截断**。
- Reset 是 **flash 绝对地址**，文件里不声明加载基址。若基址 = `0x10000`，
  两版全部向量都落回文件内（v1_06 `0x3D5DC−0x10000=0x2D5DC < 0x334D0`；
  v1_09 `0x1A5A8−0x10000=0xA5A8 < 0x33380`）。`[推测]`
- 同厂商整车 MCU `fsl_app.s19` 的向量表也在 `0x8000`（应用区起点），
  说明该厂商习惯把应用放在非 0 基址。
- 精确基址仍需链接脚本/实车确认，但"是否截断"的问题已有答案：**否**。

> **更正**：早期推测"文件尾部被裁、v1_06 的 mcuapp 可能不完整"——已被 CRC 证据排除。

**影响**：低（不涉及 HMI）。详见 `docs/analysis/T22-mcuapp-frontback.md`。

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

## U-09 ✅ 已解 —— update_config 字段名：大小写都能工作（不是精确匹配）

**现象**：三份 `update_config.txt` 写法不一致（`ICSystem`/`ICsystem`、`timeNeeded`/`TimeNeeded`），
曾怀疑有一份会因大小写不匹配而不生效。

**已解（T15，2026-11-01，反编译 SGMWFota.apk）**：

- 解析用的是 **fastjson 1.2.61**（`JSONUtils.parseObject` → `com.alibaba.fastjson.JSON`），
  不是 Gson。
- **超时键**：fastjson 的 `smartMatch` 用 `fnv1a_64_lower()` 对键名与字段名做**小写哈希**
  （还忽略 `_` 与 `-`），所以 `timeNeeded` 与 `TimeNeeded` **都能绑定**到
  `ConfigBean.timeNeeded`（`ConfigBean.java:14`）。
- **ECU 名**：`InstallChain.java:50` 用 `equalsIgnoreCase("ICsystem")` 并在分发前规范化，
  `ICSystem` 也会被改写为 `ICsystem`。`InstallFactory` 还把 `ICDisplay` 映射到同一 `MeterOp`。
- **写错字段名**：默认开 `Feature.IgnoreNotMatch`（`JSON.java:57`），未知键**静默忽略**，
  字段取默认值（int=0），不报错、不拒包。
- **三份包都能正常解析**；"V1.09 因字段名不匹配而失效"的假设被否定。
- 三份包共同的 `"erorContinue"`（少一个 r）是被静默忽略的历史拼写，值是 false 时无影响。

**partNumber 结论（T16 补正，已验证检查逻辑）**：`仪表盘V1.09` 的 `partNumber` 是
`["","0000"]`，另两份是 `["*","0000"]`。`UsbUpdateTips.checkPartNumber()`（`UsbUpdateTips.java:462-490`）
的放行顺序是：① 有 `display` ECU → 放行；② `partNumber[0] == "*"` → 放行；
③ 否则 `persist.PartNum` 必须精确命中列表。因此 V1.09 会退化为要求 `persist.PartNum == "0000"`。
**这比字段名假说更可能是该包现场不生效的真正原因**；剩余不确定项只有一个：
实车 `persist.PartNum` 是否恰为 `0000`（需 `adb shell getprop persist.PartNum`）。
`scripts/build_instrument.py --check-config` 已把该情况报为**错误**（T16）。

**详见**：`docs/analysis/T15-update-config.md`


---

## U-10 ✅ 已解 —— 主固件块加载地址 = 0x20000000，复位入口 = 0x20245D0C

**现象**：头部 `0x1C=0x40000`、`0x20=块大小`，块首是 ARM 向量表
（`ldr pc,[pc,#0x30]` 等）。

**已解（T19，2026-11-01）**：

- 块首 `+0x00: ldr pc,[pc,#0x30]` → 字面量池 `+0x38` = **`0x20245D0C`**，即复位向量。
- 该地址处是**教科书级 ARM 启动序列**（实测反汇编）：
  ```
  0x20245D0C: msr cpsr_c, #0xd3   ; 进入 SVC、关中断
  0x20245D10: ldr sp, [pc, #0xa0] ; 设栈
  0x20245D14: bic sp, sp, #7      ; 8 字节对齐
  0x20245D18: msr cpsr_c, #0xd2   ; 切 IRQ → 设栈 …
  ```
- **加载基址 = 0x20000000**：`0x20245D0C − 0x20000000 = 0x245D0C`，正好是块内偏移，
  且该处就是上述启动代码。换算关系：**`vaddr = 0x20000000 + 块内偏移`**，
  文件偏移 = 块内偏移 + 0x40000。
- 其余向量（同样来自 `+0x20…+0x38` 的字面量池）：`0x20071798`（异常兜底，
  含 `push {ip,lr}` + `b .`）、`0x20258B80`（中断入口，`sub lr,lr,#4` + `stmdb sp!`）。

> **更正**：T18 的 `docs/SYSTEM-DATAFLOW.md` 曾写"入口 0x20258400"，是错的——
> `0x20258400`（块内 `0x258400`）实际是 `.rodata` 里的字符串
> `"NULL) failed!\n\0\0%s:%d condition(…"`，不是代码，也从未出现在向量表中。
> 错误来源：把"块首指令 PC+8+imm"直接算到了文件偏移上，漏了基址换算。

**影响**：反汇编主固件块时现在有确定的地址基准。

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

**T23 补充（2026-11-01，仪表侧 MCU 的 UART 链路）**：注意这是**两条不同的 MCU**：
U-15 讲的是整车 S32K（`fsl_app.s19`，`/dev/ttyS1`）；T23 解的是**仪表显示 MCU**
（`mcuapp.bin`）的转发链路，其帧格式为
`55 | 81 D6 | len | cmd | payload | CRC16/MODBUS(lo,hi)`，128 字节/包。
两者协议不同，不要混用。详见 `docs/analysis/T23-uart-protocol.md`。

**影响**：能解释现有升级流程，但无法自制 MCU 包/独立刷写工具；
失败无回滚（只置 `update_fail`）。

**建议**：反汇编 `upgrade_mcu`（明文 ARM/ARM64 二进制），抓 `/dev/ttyS1`
波形；或找 PATEO 的刷写工具。

---

## U-16 ✅ 已解 —— 仪表升级走 TCP 192.168.2.99:10003 → 192.168.2.100:10003

**现象**：`SGMWFota.apk` 内含 `Instrument screen installation`、
`The meter is at the upgrade node`、`Waiting Meter getSoftwareVersion`
等字符串，说明该 FOTA 客户端**具备仪表升级能力**。但仪表是独立的
AMT630HV100 单元，不在 Android 的 A/B 分区里。

**已排除/已确认**：

- 不是 `update_engine`：payload 的 13 个分区里没有仪表分区。
- 不是 `update_mcu.sh`：它只刷整车 S32K（`fsl_app.s19`），与仪表 mcuapp 不同。
- 车端只有间接字符串，没有可见的物理链路代码（CAN 诊断？UART？USB？）。

**T23 补充（2026-11-01）**：SoC 侧确实存在完整的 UART 文件传输实现
（组帧 `0x2006DED4`、CRC-16/MODBUS、128B 分块、接收分发 `0x2006E078`），
且 `net_update.c` 的 USB 入口（`0x2006A548`）就在同一模块。物理链路
（包从 USB/FOTA 到 SoC，再由 SoC 经 UART 给仪表 MCU）仍需实车抓包确认。

**影响**：可以判定"FOTA 负责分发仪表包"，但无法端到端复现仪表刷写；
也解释了为什么 P1 的仪表包只能静态分析。

**P6 实车只读采集（2026-10-31，`collected/20261031-2142`）新增证据**：

- `SGMWFota.apk` 的类名里确有
  `Lcom/sgmw/lingos/fota/agents/MeterAgent`、`MeterScreen`、
  `Lcom/sgmw/lingos/fota/fota/install/MeterOp`、
  `Lcom/sgmw/lingos/fota/utils/MeterHandler`（含 `MeterUpdateListener`）；
  字符串有 `containMeterEcu`、`METER_OTA`、`METER_USB`、`METER_PART_NUM`、
  `METER_MAIN_SOFT_NUM`、`METER_SCREEN_*`、`Meter screen at upgrade node`、
  `Meters are Not in the upgrade node`、`Meter Upgrade timeout after 900`。
- **没有任何 `/dev/` 节点字符串**，也没有 `tty`/串口/直接 USB 设备操作的字符串；
  `METER_USB` 更可能指“从 U 盘升级”的介质类型，而不是仪表物理链路。
- 车机侧可观测的仪表通道是 VHAL：
  `INSTRUMENT_THEME(0x21405139)`、`INSTRUMENT_SCREEN_BACKLIGHT(0x21405035)`、
  `INSTRUMENT_SCREEN_BACKLIGHT_SYNC(0x2140e307)`（`dumpsys car_service`，559 条
  属性中的 3 条）。这证明主题/背光走 VHAL，**但不能证明固件包也走 VHAL**。
- `logcat` 全缓冲区（10-27 10:07 → 10-31 12:25）没有任何
  `Instrument`/`Meter`/`ICSystem` 业务日志；`logcat -s Fota` 只有缓冲区头。
  采集时车辆 P 档驻车、露营模式，不能据此排除。

**已解（T24，2026-11-01，反编译 MeterHandler/SocketClient）**：

- 传输层是 **TCP**，不是 CAN/UART：
  `SocketClient.connect()` → `bind(192.168.2.99:10003)`、
  `connect(192.168.2.100:10003)`，两个地址**硬编码**。
- 帧：`FF 5A FF A5 | u32LE cmd | u32LE sub | u32LE len | payload | FF A5 FF 5A`，
  无 CRC，靠文件级 MD5 校验。
- 命令：112 版本 / 113 文件（1 写请求、2 数据、3 结束、4 检验）/ 115 安装条件 / 116 安装。
- 分块：1 MB 缓冲；载荷 `name[128] + fileLen(u32) + chunkLen(u32) + offset(u32) + data`。
- 支持断点续传（`113/1` 响应倒数第二个 u32 = 已收偏移）；`MeterInstalling` 存在
  SQLite（`DBCache`），掉电可续。
- **无版本比较/回滚**（客户端侧）。
- 详见 `docs/analysis/T24-instrument-protocol.md`。

**T25 补充（2026-11-01，U 盘手动升级路径，用户实证 + 代码核实）**：

- U 盘结构：**`U盘根/update/`**，放 `update_config.txt` + `upgradeFile`（仪表为 `instrument.zip`）。
- UI 入口：`ChooseUpdateWayPage` 的 **`meterUpgrade` 按钮** →
  `parseManifest(usbPath+"/update/", "ICsystem")`（`ChooseUpdateWayPage.java:118-124`）。
- 仪表路径**不读 `md5.txt`**（`OfflineVerifyChain.java:45` 对非 soc/system 直接放行），
  也不读 `instrument_versions.txt`（全 APK 0 引用）。
- 同版本可重刷：`getVersion("ICsystem")` 返回 `"ecuName:unknown"`，比较恒不相等
  （`UsbUpdateTips.java:146`）。
- 进度：0–80% 传输（`METER_USB` ×0.8），80–100% 仪表自装（240 s 假进度条）。
- 详见 `docs/analysis/T25-usb-upgrade.md`。

> **更正**：此前"可能经特权服务/CarDataManager 转发，而不是直接开设备节点"的
> 推测方向对了一半——APK 确实不碰设备节点，但链路是**点对点以太网 TCP**，
> 与 VHAL/CAN 无关。

**建议**：反编译 `SGMWFota.apk` 的 `MeterHandler`/`MeterOp`，看它调用的是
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

**P6 实车只读采集（2026-10-31，`collected/20261031-2142`）新增证据**：

- `/data/misc/update_engine_log/` 有 6 份日志（2026-09-19 → 2026-10-27），
  **全部只有** `Chrome OS Update Engine starting` + `Loaded boot control hidl hal`
  + `Booted in dev mode` + `Booted non-official build`；没有任何
  `DownloadAction`/`InstallPlan`/`payload` 应用记录。其中 10-04、10-06 两次
  以 `exit code 0` 结束（归档见 `F-ota/F22-update-engine-history.txt`）。
  → 至少在这个时间窗内，`update_engine` 只作为常驻 daemon，没有执行过 A/B 升级。
- `update_engine` 的 `prefs/` 只有 `boot-id` 与 2 字节的 `previous-version`
  （`cat` 为空行），没有 `update-state`/`payload-timestamp` 之类的落地痕迹。
- `SGMWFota.apk` 内嵌了 `com.carota.agent.*`（`RemoteAgentService`、
  `IRemoteAgent`、`CacheRemoteAgent`、`TicePkgParser`），并定义广播
  `com.sgmw.lingos.fota.OTA_UPGRADE_START` / `OTA_UPGRADE_END`；
  属性字符串有 `sys.iov.sv.ota.completed`、`sys.sgmw.fota_ota`。
- 外部 `com.carota.sgmw` 在开机时由 `OtaRebootReceiver` 拉起，启动
  `DaemonService`/`SubMainService`，发 `OTA_CORE` 通知；含 `ActionSOTA`
  （`RPT-SOTA-QUERY`/`RPT-SOTA-RECORD`）、`TicePkgParser`、条件/属性处理器。
- 运行进程中同时存在：`com.sgmw.lingos.fota`（pid 1193）、
  `com.carota.sgmw`（pid 30116）、`update_engine`（pid 618）。

**结论**：职责分层更清楚了——FOTA 客户端是入口/UI + 各类 Agent，
Carota 是 SOTA/远程代理与包解析，`update_engine` 只负责 A/B 落地；
但“谁统一编排、谁最终置位 `sys.iov.sv.ota.completed`”仍没有运行日志证据。
另外，本车当前日志窗口内没有真实 OTA 活动（露营模式 + 缓冲区停在 10-31 12:25），
不能据此判断编排逻辑不存在。

**建议**：抓 OTA 全流程 logcat（`Fota`/`Carota`/`update_engine`/`SystemUpdater`），
最好在一次真实升级中抓；或反编译 `AgentService`/`RemoteAgentService` 的调用方。

---

## U-18 🟡 `/FWUpgradeInit.rc` 缺失

**现象**：`/vendor/etc/init/hw/init.mt6771.rc` 第 7 行 `import /FWUpgradeInit.rc`，
但 `system.img` 与 `vendor.img` 根目录都没有该文件（`grep` 文件列表为空）。

**可能**：由 OTA/工厂工具首次启动生成；在 `boot.img` ramdisk 根；
或该机型配置残留。本次未遍历 ramdisk，无法排除第二种。

**P6 实车只读采集（2026-10-31，`collected/20261031-2142`）新增证据**：
运行中的根目录执行 `ls -l /FWUpgradeInit.rc` 与 `cat /FWUpgradeInit.rc`
均返回 rc=1（No such file or directory，H02/H03）。因此**当前挂载根下确实
没有该文件**，与静态镜像一致；仍不能排除它只在 `boot.img` ramdisk 里，
或被 init 在早期删除。

**影响**：若它定义了升级相关服务/触发器，则相关能力在本包中不可见；
但现有 `update_mcu.sh` / `update_lcd.sh` 链路完整，不阻塞主流程。

**建议**：解包 `boot.img` 的 ramdisk 查根目录；或实车 `ls /`。

---

---

## U-19 🟢 CAN 0x53F 在仪表侧的接收入口未定位

**现象**：车机侧确认 `INSTRUMENT_THEME` → CAN 报文 0x53F（bit 15, 3 bit），
但仪表固件里找不到 0x53F 的接收处理。

> **T26 复核（2026-11-02 动态数据）**：车机 314 回调样本（23,639 + 6,156 帧）中
> **没有 0x53F**，因此动态 CAN 数据也不能补上这个入口；U-19 仍未解。
> 见 [T26](analysis/T26-can-314-dynamic-signals.md)。

**已排除**（`docs/analysis/logs/T3-scan-notes.txt`，全量扫描）：
- 主固件块与 `mcuapp.bin` 里没有 `0x53f` / `0x53F` / `1343` 常量
- 没有 `INSTRUMENT` 字符串、没有 `night`/`day` 主题名
- MOVW #0x53f 仅 2 处（`0x521dc`、`0xccda8`），反汇编确认均非 CAN 收帧分发
- 猜表扫描 44 段连续 u16 序列，无一段含 0x53f

**但已找到**：仪表侧存在日夜资源二元选择的实现——
UI 刷新函数读全局结构 `0x2207def8` 的 `byte[+0x68] & 0x3f`，
`cmp == 1` 选资源名后缀 `1`，否则选后缀 `2`
（成对资源：`DrivingBg1/2`、`ChargingBg1/2`、`PWR_Bg1/2`、
`DrivingBg_OneLane1/2`、`DrivingBg_ThreeLane1/2`、`DrivingBgAdorn_B1/2`）。

**影响**：不影响"改属性只能切日夜配色"这一结论（已可从资源侧独立证明），
只影响"车机→仪表"这一段链路的完全闭环。

**后续（T7/T8 已做）**：
- 「字符串混淆」前提**已推翻**：mcuapp 的有效字符串全是明文
- 代码区**既非压缩也非加密**（H1=4.49 与真代码 4.48 同级；
  同内容跨偏移逐字节相同，排除位置相关密钥）。剩余假说：
  内容相关的带状态重映射，或该文件本就不是代码段
- 因此「解混淆 → 找 UART」这条路径**已关闭**

**建议**：
1. 反汇编 `update.bin` 的 `net_update.c` 模块（0x293C00–0x2B7800），
   读 `uup_mcufile` 的 `frontfilesize`/`backfilesize`，
   确认 mcuapp.bin 是否只是 OTA 子文件之一（指针超出文件尾 0xCC80 字节支持此说）
2. 实车在切换日夜瞬间抓 CAN 总线，确认 0x53F 的实际字节布局（最直接）
3. 实车抓 MCU 升级时的 UART，看是否有回读明文

---

## U-20 🟢 结构 `0x2207def8 +0x68` 的写入方未定位

**现象**：已确认该字节的 `& 0x3f` 结果决定日夜资源选择，但找不到写它的指令。

**已排除**：对 `str`/`strh`/`strb` 且基址可追溯到该字面量的扫描，命中 0 处。

**推断**：不是被直接写的，可能经 `memcpy` 或指针别名
（先 `r0 = struct + off` 再写）。

**影响**：不影响结论，只影响能否静态确认"0x53F bit15 → 该字段"的映射。

**建议**：搜 `memcpy` 目标覆盖该地址的调用点；或在该结构的初始化函数里下断点（需动态调试）。


## U-21 ✅ 已解 —— UI `.bin` 的写回（bin → XML → bin）

**现象**：能解析 UI `.bin`（T1），但没有可靠的写回工具，改布局无法落地。

**已解（T13，2026-11-01）**：

- `scripts/awtk_bin2bin.py`：解析 / 原样回写 / 编辑 / XML 互转
- **原样往返 byte-identical：10/10** 个 UI `.bin`（v1_06 4、v1_09 2、v3_0_14 4）
- **XML 往返也是 byte-identical**（顺序与换行完整保留）
- 加分项：`styles/default.bin` 往返 **3/3 byte-identical**
- 两条易错点：① 顶层控件列表**没有**结束符（写多了会多 1 字节）；
  ② XML 属性值里的换行必须写成 `&#10;`，否则被 XML 规范化成空格
- 详见 `docs/analysis/T13-bin-roundtrip.md`

**剩余风险**：未上车验证；XML 是本工具自定义格式，不是 AWTK 官方 `ui_xml_writer` 的语法。


## U-22 ✅ 已解 —— ROMA 重打包（改资源后写回）

**现象**：能解 ROMA（846 文件），但没有重打包工具，改完的资源写不回去，链路是断的。

**已解（T14，2026-11-01）**：

- `scripts/roma_repack.py`：原样重建 / 单文件替换 / 修 CRC
- **原样重建 byte-identical 3/3**（v1_06 558 条、v1_09 846 条、v3_0_14 558 条），
  从解包目录重建也一致
- **对齐粒度是 64 字节，不是之前记录的 32 字节**：`next = prev + align64(size)`，
  v1_09 845/845 命中，按 32 只有 416/845
- `scripts/build_instrument.py` 端到端出包（改资源→重打 ROMA→重组 UPDF→修三处 CRC→zip→md5.txt）
- 场景 A（同大小替换）/ B（变大小，UPDF size 与 total 同步更新）/ C（改 UI 布局）全部 PASS
- 详见 `docs/analysis/T14-repack.md`

**剩余风险**：未上车；不支持 BANI 长度变化（会移动 ROMA 偏移）。


---

## U-23 ✅ 已解 —— 日夜主题的切换机制

**现象**：`/vendor/theme/{day,night}` 各 13 个 APK，T10 已证不是 RRO，
但切换方式未知。

**已解（T21，2026-11-01）**：

- 机制：厂商换肤框架 **`com.qg.skin`**（存在于 Launcher / SystemUIPlugin / Setting 等，
  各 50+ 处引用）
- **主题 APK 从不被安装**：`/vendor/theme` 不是 PackageManager 扫描目录；
  `SkinManager.getSkinResource()` 用 `getPackageArchiveInfo()` 读包名，
  再反射调用 `AssetManager.addAssetPath(path)` 挂成资源源
  （`SkinManager.java:212`）
- 资源查找：`getIdentifier(entryName, type, skinPackageName)`
  （`SkinManager.java:340/359/377`）——按**条目名+类型+包名**，不看资源 ID
- 切换触发：`Settings.Global["com_qg_skin_custom_path"]` 指向
  `/vendor/theme/night` 或 `/vendor/theme/day`，各应用 `SkinManager` 监听后 `load()`
- 文件名**硬编码**在各应用 `init()`（如 `SGMWLauncher_ThemeDay.apk`），改名会加载失败
- 三对同名包（Music/MessageBox/UserCenter）不是"卸载重装"，
  而是同一套源码的两个构建变体，靠两个文件名区分

**对二次开发的意义**：车机侧换肤**不需要平台签名、不需要安装**，
只需能写 `/vendor/theme/{day,night}/`（root/remount），替换 APK 内的资源即可。

**详见**：`docs/analysis/T21-theme-switch.md`

## 汇总

| 编号 | 主题 | 状态 | 是否阻塞重打包 |
|---|---|---|---|
| U-01 | UPDF 头校验 | ✅ **CRC-32/MPEG-2** | ~~是~~ 已解除 |
| U-02 | BANI 校验 | ✅ | 是（改 BANI 时，已解） |
| U-03 | ROMA 头校验 | ✅ **CRC-32/MPEG-2** | ~~是~~ 已解除 |
| U-04 | BANI 头字段 | 🟡 | 是（+0x30 已解，+0x18 仍推测） |
| U-05 | AWTK 版本 | ✅ **1.7–1.8 区间** | 否（格式已确认） |
| U-06 | mcuapp 编码 | 🟡（T22 排除 front/back 解释） | 否（HMI 不受影响） |
| U-07 | v1_06 复位入口 | ✅ 非截断（链接基址问题） | 否 |
| U-08 | 样式表 window 槽 | 🟡 | 否 |
| U-09 | update_config 字段 | ✅ **大小写均可用**；真问题在 partNumber | ~~是~~ 已解除 |
| U-10 | 主固件加载地址 | ✅ 0x20000000 / 入口 0x20245D0C | 否 |
| U-11 | `.inc` 注册文件 | 🟢 | 否 |
| U-12 | 版本号矛盾 | 🟢 | 否 |
| U-13 | BANI 帧用途 | 🟢 | 否 |
| U-14 | payload 类型枚举 | 🟡 | 是（自制 payload 时） |
| U-15 | 整车 MCU 刷写传输 | 🟡（编排已解；T23 解的是**仪表** MCU 的 UART，两者不同） | 是（自制 MCU 包时） |
| U-16 | 仪表包物理链路 | ✅ **TCP 192.168.2.99→192.168.2.100:10003**（T24） | ~~是~~ 已解除 |
| U-17 | FOTA/Carota/update_engine 边界 | 🟡（分层更清楚，编排者仍未观测） | 否 |
| U-18 | `/FWUpgradeInit.rc` 缺失 | 🟡（运行时根目录也确认不存在） | 否 |
| U-19 | CAN 0x53F 仪表侧接收入口 | 🟢（日夜二元选择已找到，入口未定位） | 否 |
| U-20 | 结构 `0x2207def8+0x68` 写入方 | 🟢（可能经 memcpy/别名） | 否 |
| U-21 | UI `.bin` 写回 | ✅ **往返 byte-identical** | ~~是~~ 已解除 |
| U-23 | 日夜主题切换机制 | ✅ **com.qg.skin 框架**（addAssetPath，不安装） | 否 |
| U-22 | ROMA 重打包 | ✅ **重建 byte-identical** | ~~是~~ 已解除 |
