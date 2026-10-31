# T18: 全局一致性审计

> 方法：`scripts/t18_audit.py`（机械 grep，不靠"读一遍觉得没问题"）。
> 覆盖 `docs/` 下 39 份 Markdown、约 11,800 行；原始命中明细见
> `docs/analysis/logs/T18-audit-raw.txt`。
> 结论：**发现并修正 17 处问题，1 处待裁决**；U-xx 编号无悬空、无状态冲突。
> **T19 补充**：新增「单点事实审计」——发现 1 处**唯一出现的错误地址**（`0x20258400`），
> 这类错误 T18 的「多点一致性」方法查不出来（详见 §7）。

## 结论摘要

| 类别 | 结果 |
|---|---|
| 关键事实 | 23 条台账，其中 **6 条**在旧文档里写错（主题包性质/数量、ROMA 对齐、校验状态、AWTK 版本、mcuapp 编码） |
| 已修正 | 17 处（含 2 处历史文档加「快照」横幅，原文不改；1 处为 T19 修正的错误地址） |
| 编号一致性 | U-01…U-22 全部存在；**悬空引用 0**；汇总表与章节标题状态**全部一致** |
| 待裁决 | 1 处（`仪表盘V1.09` 是否真被零件号拦下——需实车 `persist.PartNum`） |
| 历史文档 | T6-conclusion、FINDINGS-roma 保留原貌，仅加横幅；T7/T8 已有更正标注 |

## 1. 关键事实台账

| # | 事实 | 正确值 | 主要出现位置 | 一致性 | 处理 |
|---|---|---|---|---|---|
| 1 | UPDF 容器 | magic `"UPDF"`、version 3、总长在 `+0x08` | UPDF-FORMAT.md、T9、T14、README | ✅ | — |
| 2 | BANI 偏移 / 大小字段 | `0x3C0000`；大小取 `+0x20` | UPDF-FORMAT.md、T12、ARCHITECTURE.md | ✅ | — |
| 3 | ROMA 偏移 | `0x4C0000` | 同上 | ✅ | — |
| 4 | **ROMA 对齐粒度** | **64 字节**（`prev + align64(size)`） | UPDF-FORMAT.md:155、T14、UNKNOWNS | ❌ 原写 32 | **已改**（保留更正说明） |
| 5 | 三处校验算法 | CRC-32/MPEG-2，poly `0x04C11DB7`、init `0xFFFFFFFF`、xorout 0 | UPDF-FORMAT.md §7、T9、T12、ARCHITECTURE.md | ❌ 多处仍写"未解" | **已改** |
| 6 | 修复顺序 | BANI → ROMA → UPDF | T14、WORKFLOW、updf_checksum docstring | ✅ | — |
| 7 | **AWTK 版本** | **1.7–1.8 区间**（主推 1.8.x） | UNKNOWNS U-05、AWTK-UI.md:202、T11 | ❌ 旧文仍写"候选 1.5.x–1.8.x" | **已改**（标为作废的历史推理） |
| 8 | UI 魔数 | `0x11221212` | T13、AWTK-UI.md、UPDF-FORMAT.md | ✅ | — |
| 9 | widget_desc | 48 B = `type[32] + 4×int32` | T13、T11、ARCHITECTURE.md | ✅ | — |
| 10 | 仪表 SoC | AMT630HV100 + FreeRTOS | ARCHITECTURE.md、MCU.md、T3 | ✅ | — |
| 11 | 车机 SoC | MT8666P（MT6771）+ Android 9 + A/B | ARCHITECTURE.md、PARTITIONS.md | ✅ | — |
| 12 | **主题包性质** | **日夜两套完整应用，不是 RRO** | FILESYSTEM.md:116/138/194、APPS.md:19/20/26/50/225/232、ARCHITECTURE.md:45/103/301、T6:68 | ❌ 9 处仍写 RRO | **已改 9 处** |
| 13 | 主题包数量 | **13 对**（不是 15） | T10、APPS.md、FILESYSTEM.md | ✅（仅 T10 标题保留"更正 15 个"） | — |
| 14 | 真 RRO | 仅 `vendor/overlay/SysuiDarkTheme` → `com.android.systemui` | T10、APPS.md | ✅ | — |
| 15 | INSTRUMENT_THEME | `0x21405139`；`1=夜间 / 2=日间`，其余值等价 2 | ARCHITECTURE.md:207/321、T1、T6 | ✅ | — |
| 16 | CAN 0x53F | bit15 起 3 bit；与 UI 模式**交叉映射**（UI 1=日/2=夜） | T1/T2/T6、ARCHITECTURE.md | ✅ | — |
| 17 | update_config 字段 | 大小写均可（fastjson 1.2.61 小写哈希 + `equalsIgnoreCase`） | T15、UNKNOWNS U-09、OTA-FLOW.md | ✅ | — |
| 18 | partNumber 陷阱 | 首项必须 `"*"`（或含 display ECU） | T16、OTA-FLOW.md、UNKNOWNS U-09 | ✅ | — |
| 19 | mcuapp 编码 | **既非压缩也非加密**（H1=4.49） | MCU.md:84、T8、UNKNOWNS U-06 | ❌ MCU.md 仍写"编码或加密" | **已改**（加 T8 更正） |
| 20 | ROMA 文件数 | v1_09 846 / v1_06 558 / v3_0_14 558 | 各处 | ✅ | — |
| 21 | UI bin 往返 | 10/10 byte-identical；样式表 3/3 | T13、README、ARCHITECTURE 第 1–3 环 | ✅ | — |
| 22 | BANI 帧数 | v1_09 90 / v1_06 81，等于 JPEG SOI 数 | T12、UPDF-FORMAT.md | ✅ | — |
| 23 | U 编号 | U-01…U-22 | UNKNOWNS、INDEX、PROGRESS、analysis | ✅ 无悬空 | — |

> 台账里"✅"表示所有出现位置表述一致；"❌"的 6 条都已在本轮修正。

## 2. 已修正清单（文件:行 → 改法）

| # | 位置 | 原表述 | 修正 |
|---|---|---|---|
| 1 | `docs/ARCHITECTURE.md:45` | 架构图 "13+13 个 RRO 主题叠加包" | 改为"日/夜主题应用(非 RRO)" |
| 2 | `docs/ARCHITECTURE.md:103` | "日/夜间主题是 **RRO 叠加包**…由框架叠加" | 改为完整应用，并加 T10 更正说明与真 RRO 位置 |
| 3 | `docs/ARCHITECTURE.md:301` | "主题层可通过 RRO 叠加包调整，不需要改主 APK" | 改为"完整应用，同样需要平台签名" |
| 4 | `docs/FILESYSTEM.md:116` | "日/夜主题 RRO 叠加包" | 改为"日/夜主题应用…不是 RRO（T10）" |
| 5 | `docs/FILESYSTEM.md:138` | "13 对 RRO 主题叠加包" | 前加 T10 更正块，改为"13 对日/夜主题应用" |
| 6 | `docs/FILESYSTEM.md:194` | 可信度表 "主题是 RRO" | 改为"主题**不是** RRO（T10）" |
| 7 | `docs/APPS.md:19/20` | "日间/夜间 RRO 主题" | 改为"主题应用，非 RRO" |
| 8 | `docs/APPS.md:26` | "26 个包是资源叠加包（RRO）" | 改为完整应用（含 dex/arsc、无 `<overlay>`） |
| 9 | `docs/APPS.md:50/225/232` | "RRO 由它管理"、"独立 RRO 包"、"/vendor/theme 为 RRO" | 逐条改为主题应用；`/vendor/overlay` 才是 RRO |
| 10 | `docs/analysis/T6-conclusion.md` | 整篇把 RRO/校验未解当作结论 | 顶部加"T6 快照，多条已被推翻"横幅，原文保留 |
| 11 | `docs/UPDF-FORMAT.md:155` | "每个文件 32 字节对齐" | 改为 64，并加 T14 更正与命中率证据 |
| 12 | `docs/UPDF-FORMAT.md:45 / §7 / 表格 +0x18/+0x24/+0x30` | "算法未解""未知" | 改为已解，并保留"历史记录"说明为什么 T1 没试出来 |
| 13 | `docs/MCU.md:84` | "代码区经过厂商自定义的编码或加密" | 加 T8 更正：既非压缩也非加密 |
| 14 | `docs/AWTK-UI.md:202` / `UNKNOWNS.md:104` | "候选 1.5.x–1.8.x" | 标为已作废的旧推理，指向 T11 |
| 15 | `docs/FINDINGS-roma.md` | 外部快照里 "CRC32 待验证" | 顶部加"外部输入快照"横幅，原文不改 |
| 16 | `docs/ARCHITECTURE.md:247/325`、`docs/INDEX.md:29/30/31` | 校验"未解"、AWTK"未定" | 改为已解/已定 |


## 3. 过时标记扫描结果

对全库 `[推测]` / `未解` / `待查` 做反向核对（后来是否已解决）：

| 标记所在 | 当时结论 | 后续状态 | 处理 |
|---|---|---|---|
| UPDF-FORMAT.md §7「算法未知」 | 未解 | T9/T12 已解 | 已改 + 历史说明 |
| UPDF-FORMAT.md:45「0x0C 未解」 | 未解 | 同上 | 已改 |
| ARCHITECTURE.md §8「BANI 校验未解」 | 未解 | T12 已解 | 已改 |
| ARCHITECTURE.md:247「受 U-01/U-03 阻塞」 | 阻塞 | T9/T14 已解 | 已改 |
| INDEX.md「头校验未解 / 版本未定 / 解析为推测」 | 未解 | T9/T11/T15 | 已改 |
| MCU.md「自定义编码或加密」 | 推测 | T8 部分推翻 | 已加更正 |
| AWTK-UI.md / UNKNOWNS U-05「1.5.x 候选」 | 推测 | T11 定论 | 已标作废 |
| T7 文档「无分段边界 / 位置相关编码」 | 结论 | T8 推翻 | T7 顶部已有 T8 更正横幅（早前已加） |
| T10 文档「15 个」 | 计数错 | T10 自身已更正 | 保留（是更正记录本身） |
| FINDINGS-roma「CRC32 待验证」 | 外部快照 | T9/T12 已解 | 加横幅，不改原文 |

**仍属有效的 `[推测]`**（未解决，不是过时）：U-04 的 `+0x18=30` 语义、
U-06 mcuapp 编码机制、U-15/U-16/U-19 的实车链路。这些在 `UNKNOWNS.md` 有对应条目。

## 4. 编号与术语一致性

- **U-xx**：`UNKNOWNS.md` 定义 U-01…U-22 共 22 条；全库引用无悬空
  （脚本检查 `referenced - defined == ∅`）。
- **状态一致**：汇总表的 ✅/🟡/🔴 与各章节标题逐条比对，**0 处冲突**。
- **T-xx / P-xx**：T 是分析任务（`docs/analysis/T*.md`），P 是阶段（`PROGRESS.md`）。
  两者不是一一对应，此前没有总表——本轮在 `docs/SYSTEM-DATAFLOW.md` 末尾给出对应关系。
- **术语统一**：本轮统一了三个易混词——
  - "主题包" = `/vendor/theme/{day,night}` 下的完整应用（**不是** RRO）；
  - "RRO" 只用于 `/vendor/overlay/SysuiDarkTheme`；
  - "ROM A/UPDF/BANI" 校验统称"三处校验"。

## 5. 待裁决（不自行拍板）

| 问题 | 甲方证据 | 乙方证据 | 建议 |
|---|---|---|---|
| `仪表盘V1.09` 是否真的过不了零件号校验 | `UsbUpdateTips.checkPartNumber()` 只在 `partNumber[0]=="*"` 或命中 `persist.PartNum` 时放行；该包首项为空（T16） | 该包在现场是否真的失败，没有日志/实车证据 | 实车 `adb shell getprop persist.PartNum` 一条命令即可裁决 |

## 6. 复现审计

```bash
python3 scripts/t18_audit.py
# -> docs/analysis/logs/T18-audit-raw.txt（每条事实的全部出现位置）
```

脚本会打印：文档数、U-xx 定义数、悬空引用、状态冲突、更正类字样计数。

---

## 7. 单点事实审计（T19 新增）

### 7.1 为什么需要这一类检查

T18 的方法是「grep 关键事实 → 比较多处表述是否一致」。
它抓不到**只出现一次**的错误值：没有对照物，自然"一致"。

T19 验收时发现 `docs/SYSTEM-DATAFLOW.md:148` 的
`主固件块（明文 ARM，入口 0x20258400）` 是错的——这个值全库只出现一次。

### 7.2 方法

- `scripts/t18_audit.py` 新增 `single_fact_audit()`：
  1. 用 `0x[0-9A-Fa-f]{4,}` 提取全部文档中的十六进制常量；
  2. 统计每个值的出现次数与所在文件；
  3. 与 `scripts/**` 和 `docs/analysis/logs/**` 中出现过的十六进制集合求差；
  4. 输出「仅出现 1 次且脚本/日志里查不到」的清单
     （`docs/analysis/logs/T18-single-facts.txt`）。
- **结果规模**：文档中 540 个不同的十六进制常量；其中 **262 个**属于
  「单点且无脚本支撑」。
- 262 个不能全当错误——人工分了三类：

| 类别 | 例子 | 是否算问题 |
|---|---|---|
| **证据引用**：从某次 dump/反汇编里抄来的地址 | T7 的字符串偏移 `0x26E050`、T1 的 `0x1066B2` | 否（但应指向日志） |
| **推导值**：由别的量算出来的 | `0x2CBB2C` = 0x40000+0x28BB2C | 否（可复算） |
| **断言值**：直接写在结论里、没有计算过程 | `0x20258400` | **是**（本次唯一一处） |

### 7.3 架构级数值逐条核验

只审「偏移 / 大小 / 地址 / 魔数 / 版本 / 数量」，跳过字段宽度等格式细节
（后者有往返测试佐证）。

| 值 | 出现位置 | 脚本/日志支撑 | 核验方式 | 判定 |
|---|---|---|---|---|
| `0x20258400` | SYSTEM-DATAFLOW.md:148（旧） | ❌ 无 | 该处实际是 `.rodata` 字符串 `"NULL) failed!…"`；向量池中从未出现 | **错误** → 已改为 `0x20245D0C` |
| `0x20245D0C` | SYSTEM-DATAFLOW.md:148 / UNKNOWNS U-10 | ✅ 向量池 `+0x38` | 反汇编：`msr cpsr_c,#0xd3` → 设栈 → 切 IRQ/FIQ，典型 ARM 启动序列 | 已验证 |
| `0x20000000`（基址） | 多处 | ✅ | `0x20245D0C − 0x20000000 = 0x245D0C`，正好是块内偏移且该处即启动代码 | 已验证 |
| `0x20071798` / `0x20071BFC` / `0x20071700` / `0x20071648` / `0x20071CC0` | 向量池 | ✅ 池 `+0x24…+0x30` | 直接读块首 `ldr pc` 的目标 | 已验证 |
| `0x20258B80` | 向量池 | ✅ 池 `+0x34` | 块内 `0x258B80`，`sub lr,lr,#4` + `stmdb sp!`（中断入口形态） | 已验证 |
| UPDF 头 `0x40000` / 块大小 `0x28BB2C`(v1_06)、`0x28C2E7`(v1_09) | UPDF-FORMAT | ✅ 头字段 | 直接读 `+0x1C`/`+0x20` | 已验证 |
| BANI `0x3C0000` / `0xB5C90`、`0x9D068` | 多处 | ✅ UPDF 条目表 | 程序化解析三份包 | 已验证 |
| ROMA `0x4C0000` / `0xE8A7C0`、`0x25E55C0` | 多处 | ✅ UPDF 条目表 | 同上 | 已验证 |
| 文件总长 `0x134A7C0` / `0x2AA55C0` | UPDF-FORMAT | ✅ 头 `+0x08` | 与文件实际长度一致 | 已验证 |
| `0x11221212`（UI 魔数） | T13/AWTK-UI 等 | ✅ 上游源码 + 10/10 往返 | 10 个 UI bin 全命中 | 已验证 |
| 样式表魔数 `0xFAFBFCFD`、`0x497C`、187/188 | T11/T13 | ✅ 脚本解析 + 往返 | 3/3 byte-identical | 已验证 |
| `0x04C11DB7` / `0xFFFFFFFF` / xorout `0` | T9/T12 | ✅ 固件反汇编 + 表比对 + 4/4 值 | `0x200B4228` 循环体 + 256 项表完全一致 | 已验证 |
| `0x2023D818`（CRC 表） | T9 | ✅ 反汇编字面量 | 表首项 `0,0x04C11DB7,…` 与手算表一致 | 已验证 |
| `0x21405139`（INSTRUMENT_THEME） | ARCHITECTURE/T1 | ✅ T1 反汇编立即数 | 唯一立即数比较 | 已验证 |
| `0x53F`（CAN） | T1/T2/T6 | ✅ 反编译 + 反汇编交叉 | — | 已验证 |
| `0x20007000` / `0x0003FD4D`（fsl_app） | PARTITIONS | ✅ S19 | 文件偏移 `0x8000` 处直接读出 | 已验证 |
| `0x29E91`（payload 数据起点） | PARTITIONS | ✅ payload 头 | `0x18 + manifestLen(171377) + sigLen(264)` = 0x29E91 | 已验证（可复算） |
| `0x1A5A8` / `0x34FE8`（mcuapp 复位） | MCU.md | ✅ 向量表文件 | `word[1]`（v1_06 超出文件尾是 U-07） | 已验证 |

### 7.4 结论与流程改进

1. **T18 的"一致性"审计不足以覆盖单点事实**：一个错误值如果只写一次，
   多点比对永远通过。本轮把这类检查补进了脚本。
2. **262 个单点值里只有 1 个是错的**，其余是证据引用或可复算的推导值。
   说明整体质量尚可，但流程上应要求：
   - 新的架构级数值必须**至少一处脚本/日志可复现**；
   - 推导值要写出算式（如 `0x2CBB2C = 0x40000 + 0x28BB2C`）；
   - 引用 dump 的地址要标注来源日志文件。
3. **复查命令**：
   ```bash
   python3 scripts/t18_audit.py          # 末尾会打印单点清单
   head -40 docs/analysis/logs/T18-single-facts.txt
   ```
