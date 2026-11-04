# 文档地图

> 所有文档都在 `docs/`。每份一句话摘要 + 可信度。
> 可信度口径：**已验证** = 有命令输出/文件内容直接支撑；**推测** = 有间接证据；
> **未解** = 详见 `UNKNOWNS.md` 对应编号。

## 文档分级（先看这里）

| 级别 | 含义 | 文档 |
|---|---|---|
| **★ 必读** | 5 分钟看懂项目 | [README](../README.md)、[HANDOVER](HANDOVER.md)、[WORKFLOW](WORKFLOW.md)、[SYSTEM-DATAFLOW](SYSTEM-DATAFLOW.md)、[GAPS](GAPS.md) |
| **◆ 参考** | 做具体事时查 | [ARCHITECTURE](ARCHITECTURE.md)、[UNKNOWNS](UNKNOWNS.md)、[UPDF-FORMAT](UPDF-FORMAT.md)、[OTA-FLOW](OTA-FLOW.md)、[PARTITIONS](PARTITIONS.md)、[MCU](MCU.md)、[APPS](APPS.md)、[SERVICES](SERVICES.md)、[FILESYSTEM](FILESYSTEM.md)、[ENVIRONMENT](ENVIRONMENT.md) |
| **◆ 参考（大文件）** | 3,000 行级别的自动生成表，按需检索，别通读 | [AWTK-UI](AWTK-UI.md)（3,194 行，控件树大表）、[RESOURCE-INVENTORY](RESOURCE-INVENTORY.md)（908 行）、[ADB-COLLECTION-PLAN](ADB-COLLECTION-PLAN.md)（1,054 行，采集计划） |
| **○ 研究记录** | 「怎么解出来的」，追溯用 | [analysis/T1–T26](analysis/)（23 份，含 T11b；缺号任务只更新了既有文档 + [TASKS](analysis/TASKS.md)） |
| **△ 归档** | 已被取代 / 仅历史价值 | [FINDINGS-roma](FINDINGS-roma.md)、[FINDINGS-awtk](FINDINGS-awtk.md)、[FINDINGS-manifest](FINDINGS-manifest.md)（外部输入快照）、[RESOURCE-DIFF](RESOURCE-DIFF.md)、[ANDROID-MANIFEST](ANDROID-MANIFEST.md)（BSP 侧）、[ADB-QUICKSTART](ADB-QUICKSTART.md)（仅在实车采集时用） |

> 分级依据：★ = 决定"项目是什么/怎么用"；◆ = 具体核对参数；
> ○ = 过程记录，结论已被 T 系列收口；△ = 结论已被后续任务取代或属外部快照。

## ★ 使用者入口

| 文档 | 一句话摘要 | 可信度 |
|---|---|---|
| [WORKFLOW.md](WORKFLOW.md) | **操作手册**：换仪表图标 / 改 UI 布局 / 换开机动画 / 完整出包 / 刷入车机 / 验证清单 / 失败排查。所有命令均已实测 | 命令已验证（2026-11-01） |
| [HANDOVER.md](HANDOVER.md) | **交接导读**：30 秒版本、能力边界、关键事实速查卡、阅读顺序、踩过的坑 | — |

## 审计、串联与缺口（P18）

| 文档 | 一句话摘要 | 可信度 |
|---|---|---|
| [AUDIT.md](AUDIT.md) | 全局一致性审计：23 条关键事实台账、17 处修正清单、编号/状态一致性、**单点事实审计**（540 个常量交叉核对）、1 处待裁决 | 机械核对（`scripts/t18_audit.py`） |
| [SYSTEM-DATAFLOW.md](SYSTEM-DATAFLOW.md) | 按系统结构串联：升级包生命周期 / 日夜切换 / 二次开发生效 三条链 + 系统全景图 | 每环标注 已验证/推测/未解 |
| [GAPS.md](GAPS.md) | 剩余缺口 A（本地可补）/ B（必须实车）/ C（拿不到）与 Top 5 优先级 | — |

## 总览类

| 文档 | 一句话摘要 | 可信度 |
|---|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | 车机（MT8666P + Android 9 + S32K MCU）与仪表（AMT630HV100 + FreeRTOS）双单元架构、进程链、对外接口、仪表 HMI 二次开发六环可行性矩阵 | 架构已验证；CAN 完整串联与仪表物理链路为推测（U-16） |
| [FILESYSTEM.md](FILESYSTEM.md) | `system.img` / `vendor.img` 的只读文件树、目录体积、AVM 标定、主题包、固件文件 | 已验证 |
| [APPS.md](APPS.md) | 94 个 APK 的包名/版本/体积清单，重点标注 HMI、CarService、SGMWFota、SGMWCarota | 已验证（未解析 `resources.arsc` 应用名） |
| [SERVICES.md](SERVICES.md) | init 启动链、PATEO/SGMW/AVM/OTA 服务表、属性表、开机阶段与自启 | 已验证（静态定义）；运行期行为未验证 |
| [ADB-QUICKSTART.md](ADB-QUICKSTART.md) | 到车边照着敲的速查：连接、验证、分步采集 | — |
| [ADB-COLLECTION-PLAN.md](ADB-COLLECTION-PLAN.md) | 123 个采集项、A–J 十维度、只读约束与连接分叉 | 已执行（P6，2026-10-31；APK 未拉取） |
| [UNKNOWNS.md](UNKNOWNS.md) | 全部未解问题（U-01…U-22），含已排除项、影响与验证建议 | — |

## 仪表（P1）

| 文档 | 一句话摘要 | 可信度 |
|---|---|---|
| [UPDF-FORMAT.md](UPDF-FORMAT.md) | UPDF v3 容器布局：头 0x24、主固件块 @0x40000、BANI @0x3C0000、ROMA @0x4C0000 | 布局已验证；三处校验已解（T9/T12） |
| [MCU.md](MCU.md) | 仪表显示模组 MCU（`mcuapp.bin`，F410S/F411S）身份、向量表与代码区 | 头部/字符串已验证；代码编码未解（U-06） |
| [AWTK-UI.md](AWTK-UI.md) | 三个 UI `.bin` 的控件树、尺寸/坐标/属性、样式表、按控件名绑定的数据字段 | 格式已验证；AWTK 版本 1.7–1.8（U-05 已解） |
| [OTA-FLOW.md](OTA-FLOW.md) | 仪表 `update/` 包结构、`update_config.txt`/`md5.txt`/`instrument_versions.txt`、三包版本号矛盾（原样记录）、整车 OTA 对照 | 包结构已验证；车端解析已定论（U-09 已解） |
| [RESOURCE-DIFF.md](RESOURCE-DIFF.md) | v1_06 / v1_09 / v3_0_14 三包 ROMA 文件级差异 | 已验证 |
| [RESOURCE-INVENTORY.md](RESOURCE-INVENTORY.md) | v1_09 的 846 个资源按类型/前缀/用途分类 | 已验证 |
| [FINDINGS-roma.md](FINDINGS-roma.md) | 监督者提供的 ROMA/UPDF 现场侦察记录 | 外部输入；P1 已用自写脚本独立复核 |
| [FINDINGS-awtk.md](FINDINGS-awtk.md) | 监督者提供的 AWTK/UI 二进制侦察记录 | 外部输入；P1 已独立复核 |

## 车机（P2/P3）

| 文档 | 一句话摘要 | 可信度 |
|---|---|---|
| [ANDROID-MANIFEST.md](ANDROID-MANIFEST.md) | 1095 个 project 的 repo manifest：MTK 平台、SGMW/PATEO/Xauto 定制项、copyfile/remove-project | 已验证 |
| [PARTITIONS.md](PARTITIONS.md) | `payload.bin`（CrAU v2，13 分区，3013 操作）解包与 SHA-256 校验；`fsl_app.s19` 向量表 | 已验证；操作类型枚举差异待解（U-14） |
| [manifest-projects.csv](manifest-projects.csv) | 1095 个 project 的 CSV 明细 | 已验证 |
| [FINDINGS-manifest.md](FINDINGS-manifest.md) | 监督者提供的 manifest 侦察记录 | 外部输入；P2 已独立复核 |

## 环境

| 文档 | 一句话摘要 | 可信度 |
|---|---|---|
| [ENVIRONMENT.md](ENVIRONMENT.md) | macOS 工具链盘点：7zz、Python、lz4/protobuf；缺失工具的替代方案 | 已验证 |

## 代码与数据

| 路径 | 用途 |
|---|---|
| `scripts/parse_updf.py` | 解析 UPDF 头/条目表 |
| `scripts/roma_extract.py` | 解包 ROMA 容器 |
| `scripts/diff_roma.py` | 多包 ROMA 差异 |
| `scripts/awtk_bin2tree.py` | UI `.bin` → 控件树文本 |
| `scripts/awtk_style2tree.py` | 样式 `.bin` → 文本 |
| `scripts/classify_roma.py` | 资源分类统计 |
| `scripts/parse_manifest.py` | repo manifest → CSV/统计 |
| `scripts/parse_payload.py` | `payload.bin` 元数据/manifest 解析 |
| `scripts/extract_payload.py` | 按操作类型重建分区镜像 |
| `scripts/parse_s19.py` | S-record 解析与向量表 |
| `scripts/apk_info.py` | 二进制 `AndroidManifest.xml` → 包名/版本 |
| `logs/` | 各阶段命令原始输出（本地，gitignore） |
| `extracted/` | 解包产物（本地，gitignore，含 5 GiB 镜像） |

## 阅读顺序建议

1. 先看 [ARCHITECTURE.md](ARCHITECTURE.md) 建立全局图；
2. 仪表方向：`UPDF-FORMAT → AWTK-UI → OTA-FLOW → RESOURCE-INVENTORY → RESOURCE-DIFF`；
3. 车机方向：`PARTITIONS → ANDROID-MANIFEST → FILESYSTEM → APPS → SERVICES`；
4. 任何"能不能改/能不能刷"的问题，先查 [UNKNOWNS.md](UNKNOWNS.md) 的 🔴 项。

## 静态分析（P7，INSTRUMENT_THEME 专题）

| 文档 | 一句话摘要 | 可信度 |
|---|---|---|
| [analysis/TASKS.md](analysis/TASKS.md) | 六个小任务的任务书与上下文纪律 | — |
| [analysis/T1-vhal-set-path.md](analysis/T1-vhal-set-path.md) | VHAL 侧：属性分发→报文 0x53F bit15→`RpcLib_Notify2` | 已验证 |
| [analysis/T2-writers.md](analysis/T2-writers.md) | APK 侧：PATEO settingservice 写入，值 1 夜/2 日，可逆 | 已验证 |
| [analysis/T3-instrument-side.md](analysis/T3-instrument-side.md) | 仪表侧：只有一套皮肤，日夜换图片变体；0x53F 入口未定位 | 部分（U-19） |
| [analysis/T4-enum.md](analysis/T4-enum.md) | 值域：仅 1/2 有效，其余等价于 2，≥8 被截断 | 已验证 |
| [analysis/T5-persistence.md](analysis/T5-persistence.md) | 持久化：不落 MCU，ACC 循环即恢复 | 已验证 |
| [analysis/T6-conclusion.md](analysis/T6-conclusion.md) | 汇总：风险评级、是否值得实测、路线建议 | — |
| [analysis/T7-mcuapp-decrypt.md](analysis/T7-mcuapp-decrypt.md) | mcuapp 编码：负结果，排除 12 类方法；更正"字符串混淆"误判 | 负结果 |
| [analysis/T7-supplement.md](analysis/T7-supplement.md) | 尾部第二向量表 + 疑似压缩字典表；修正"无分段边界" | 已验证 |
| [analysis/T8-mcuapp-decompress.md](analysis/T8-mcuapp-decompress.md) | 判定：代码区**既非压缩也非加密**（H1=4.49 ≈ 真代码 4.48） | 已验证 |
| [analysis/T9-checksum.md](analysis/T9-checksum.md) | ★**UPDF/ROMA 校验 = CRC-32/MPEG-2**，4/4 值 PASS，`--fix` 往返通过 | 已验证 |
| [analysis/T10-rro-theme.md](analysis/T10-rro-theme.md) | 车机主题 13 对**不是 RRO**，是日夜两套完整应用 | 已验证 |
| [analysis/T11-awtk-version.md](analysis/T11-awtk-version.md) | AWTK 版本本地指纹（2599 断言点 / 118 函数签名） | 指纹就绪 |
| [analysis/T11b-upstream-verify.md](analysis/T11b-upstream-verify.md) | ★上游比对：**AWTK 1.7–1.8**，`widget_desc_t` 48B 逐字节吻合 | 已验证 |
| [analysis/T12-bani-checksum.md](analysis/T12-bani-checksum.md) | ★**BANI 校验 = 同一 CRC-32/MPEG-2**，三版本 PASS；BANI 帧结构全部解出 | 已验证 |
| [analysis/T13-bin-roundtrip.md](analysis/T13-bin-roundtrip.md) | ★**UI bin 往返 10/10 byte-identical**，改布局已通；样式表 3/3 | 已验证 |
| [analysis/T14-repack.md](analysis/T14-repack.md) | ★**ROMA repack 3/3 byte-identical**（64B 对齐）；端到端流水线 + 场景 A/B/C | 已验证 |
| [analysis/T15-update-config.md](analysis/T15-update-config.md) | ★update_config 字段名**大小写均可**（fastjson+equalsIgnoreCase）；真问题在 partNumber | 已验证 |
| [analysis/T21-theme-switch.md](analysis/T21-theme-switch.md) | ★日夜切换 = `com.qg.skin` 换肤框架：把主题 APK 当资源包 `addAssetPath` 加载，**从不安装**；写方是 `DisplayManagerImpl.changeUiMode` | 已验证 |
| [analysis/T22-mcuapp-frontback.md](analysis/T22-mcuapp-frontback.md) | ★mcuapp.bin = front(512B)+16B 头+back 容器；CRC-32(zlib) 两版 PASS；U-07 非截断（基址问题） | 已验证 |
| [analysis/T23-uart-protocol.md](analysis/T23-uart-protocol.md) | ★SoC↔显示 MCU 的 UART 帧：`55 81 D6 len cmd payload CRC16/MODBUS`，128B 分块 | 帧格式已验证；波特率未定 |
| [analysis/T24-instrument-protocol.md](analysis/T24-instrument-protocol.md) | ★**仪表升级走 TCP 192.168.2.99:10003 → 192.168.2.100:10003**；帧 `FF5AFFA5\|cmd\|sub\|len\|payload\|FFA5FF5A`；1MB 分块、MD5、断点续传 | 传输层已验证；仪表端行为未观测 |
| [analysis/T25-usb-upgrade.md](analysis/T25-usb-upgrade.md) | ★U 盘手动升级：`U盘根/update/` + `update_config.txt`；UI「仪表升级」按钮；不需 md5.txt；同版本可重刷；支持断点续传 | 已验证 |
| [analysis/T26-can-314-dynamic-signals.md](analysis/T26-can-314-dynamic-signals.md) | ★车机 VHAL 的 314 CAN 回调：25 个 ID、10 个 SUM8、7 个信号逐点解出；样本无 0x53F，不解决 U-19 | 帧格式/7 信号已验证；总线归属未验证 |
