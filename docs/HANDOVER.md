# 交接导读

> 面向"接手这个项目的人"或"半年后的你"。
> 先读这一页，再去 [`INDEX.md`](INDEX.md) 按需深入。

## 30 秒版本

对一套 SGMW F410S 车机（车机 Android 9 + 独立仪表 FreeRTOS/AWTK）做了完整静态逆向：
**搞清了仪表 UI 的格式、校验与升级协议，并把「改仪表 UI → 重打包 → 刷回车上」做成了
可用的工具链**；所有产出都通过了包内自洽验证，**唯独没有实车刷写过**。

## 现在的状态

**能做的（都有实测）**

- 换仪表 PNG、改控件位置/属性、等长替换 BANI 开机动画帧；
- 重打 ROMA（原样重建 byte-identical）、重算三处 CRC、一条命令出完整 `update/` 包；
- 通过 U 盘 + 车机「仪表升级」按钮刷入（入口已由用户实机确认）。

**不能做的**

- 换"整套皮肤"（ROMA 只有一套 `assets/default/`）；
- 改车机 `priv-app`（需平台签名，私钥不在镜像里）；
- 解出 mcuapp 的可执行代码（编码性质已判定，但未还原）；
- 任何"已在车上验证"的承诺。

**已验证 vs 未验证**

| 已验证（代码/文件层面） | 未验证（需要实车） |
|---|---|
| 三处 CRC 算法、ROMA 重打包、UI bin 往返 | 自制包能否真正刷入并启动 |
| 仪表升级协议（TCP 帧、命令、分块、续传） | 仪表端安装行为（MD5 校验、降级策略） |
| U 盘目录与 UI 入口 | 车机哪块网卡承载 192.168.2.99 |
| 车机主题切换机制（`com.qg.skin`） | 主题替换后的运行表现 |

## 关键事实速查卡

| 项 | 值 | 出处 |
|---|---|---|
| 仪表 SoC | AMT630HV100 + FreeRTOS + AWTK 1.7–1.8 | [ARCHITECTURE](ARCHITECTURE.md)、[T11](analysis/T11-awtk-version.md) |
| 车机 SoC | MT8666P（MT6771）+ Android 9 A/B | [ARCHITECTURE](ARCHITECTURE.md) |
| update.bin 布局 | UPDF 头 0x24 / 主固件块 @0x40000 / BANI @0x3C0000 / ROMA @0x4C0000 | [UPDF-FORMAT](UPDF-FORMAT.md) |
| 三处校验 | **CRC-32/MPEG-2**（poly `0x04C11DB7` 非反射、init `0xFFFFFFFF`、xorout 0） | [T9](analysis/T9-checksum.md)、[T12](analysis/T12-bani-checksum.md) |
| 校验修复顺序 | **BANI → ROMA → UPDF** | [T14](analysis/T14-repack.md) |
| ROMA 对齐 | **64 字节**（不是 32），0xFF 填充 | [T14](analysis/T14-repack.md) |
| UI .bin | magic `0x11221212`，`widget_desc_t` 48 B | [T13](analysis/T13-bin-roundtrip.md) |
| 仪表升级 | TCP `192.168.2.99:10003 → 192.168.2.100:10003`，1,024,000 字节/包，MD5 | [T24](analysis/T24-instrument-protocol.md) |
| 升级帧 | `FF 5A FF A5｜cmd(u32LE)｜sub｜len｜payload｜FF A5 FF 5A` | [T24](analysis/T24-instrument-protocol.md) |
| U 盘路径 | `U盘根/update/`（update_config.txt + instrument.zip） | [T25](analysis/T25-usb-upgrade.md) |
| mcuapp.bin | front(512B)+16B 头+back；**zlib CRC-32** | [T22](analysis/T22-mcuapp-frontback.md) |
| SoC↔显示 MCU | UART：`55｜81 D6｜len｜cmd｜payload｜CRC16/MODBUS`，128 B/块 | [T23](analysis/T23-uart-protocol.md) |
| 车机主题 | `/vendor/theme/{day,night}` 各 13 个完整应用；`com.qg.skin` + `addAssetPath`，**不安装、不验签** | [T21](analysis/T21-theme-switch.md) |
| 仪表主题 | VHAL `INSTRUMENT_THEME(0x21405139)`，1=夜/2=日 | [ARCHITECTURE](ARCHITECTURE.md) |
| 配置字段 | `update_config.txt` 大小写均可用（fastjson 智能匹配）；partNumber 首项建议 `"*"` | [T15（含 T16 补正）](analysis/T15-update-config.md) |

## 如果你是第一次来

1. 读本页 + [`../README.md`](../README.md)（5 分钟）；
2. 读 [`SYSTEM-DATAFLOW.md`](SYSTEM-DATAFLOW.md)（系统怎么跑、三条链路）；
3. 要动手就进 [`WORKFLOW.md`](WORKFLOW.md)。

## 如果你要继续做

**纯本地能做的**（价值从高到低，详见 [`GAPS.md`](GAPS.md)）

1. A3：BANI `+0x18=30` 是否为帧率（0.5 天，价值低）；
2. A5：`struct+0x68` 写入方（4 小时，价值低）；
3. A6：FOTA/Carota 边界、A7：payload 操作枚举（各 0.5–1 天，价值低）；
4. A8：样式表尾部槽语义、A9：AWTK 精确 tag（1 小时，已知三分支无差异，优先级低）。

**必须实车的**

1. **刷一次自制包**（最高价值，需承担变砖风险）；
2. `adb shell getprop persist.PartNum`（1 条命令，裁决 V1.09 零件号问题）；
3. 抓一次仪表升级（确认车机网卡、仪表端行为、传输偏移疑点）；
4. 抓整车 MCU 刷写（U-15，`/dev/ttyS1` 协议）。

**已知死路（别再投入）**

- 试图从 mcuapp.bin 反推可执行代码：U-06 的编码既非压缩也非加密，
  front/back 也已排除，缺的是 bootloader 或已知明密文对；
- 试图用 RRO 做车机主题：机制根本不是 RRO（T21）；
- 试图在 ROMA 里加第二套主题：格式与固件都不支持多主题（T3）。

## 踩过的坑（都是"看起来对、实际错"的假设）

| 假设 | 实情 | 纠正于 |
|---|---|---|
| `/vendor/theme` 是 RRO 叠加包 | 日夜两套**完整应用**，各含 dex/arsc，无 `<overlay>` | [T10](analysis/T10-rro-theme.md) |
| 自制车机主题需要平台签名 | 换肤框架用 `addAssetPath` 加载资源，**不安装、不验签**；只需能写 `/vendor/theme` | [T21](analysis/T21-theme-switch.md) |
| 仪表升级走 CAN 或 UART | **TCP** `192.168.2.99:10003 → 192.168.2.100:10003` | [T24](analysis/T24-instrument-protocol.md) |
| `update_config.txt` 字段名大小写敏感 | fastjson 1.2.61 智能匹配（小写哈希）+ `equalsIgnoreCase`，两种写法都能用；真问题是 partNumber | [T15（含 T16 补正）](analysis/T15-update-config.md) |
| 车机对仪表"没有版本比较" | **有比较代码，但对 `ICsystem` 恒不生效**（`getVersion` 返回 `ecuName:unknown`） | [T24](analysis/T24-instrument-protocol.md)、[T25](analysis/T25-usb-upgrade.md) |
| ROMA 是 32 字节对齐 | **64 字节**；按 32 重算只有 416/845 命中 | [T14](analysis/T14-repack.md) |
| mcuapp 的字符串被混淆 | 全是明文；`strings` 抓到的乱码只是代码/数据字节 | [T7](analysis/T7-mcuapp-decrypt.md) |
| mcuapp 代码区是压缩或加密 | **两者都不是**（H1=4.49 ≈ 真代码 4.48） | [T8](analysis/T8-mcuapp-decompress.md) |
| mcuapp.bin 尾部被截断（复位入口超出文件尾） | 文件 front/back 的 CRC 全 PASS，**完整**；复位是 flash 绝对地址 | [T22](analysis/T22-mcuapp-frontback.md) |
| 主固件入口是 `0x20258400` | 该地址是 `.rodata` 字符串；真正入口 `0x20245D0C`（块内 `0x245D0C`） | [T19 审计](AUDIT.md) §7 |
| 文档改完就一致了 | GAPS/ DATAFLOW 会随 UNKNOWNS 失效，需 `sync_and_check.sh` 第 7 项检查 | [T20](../PROGRESS.md) |

## 交接时最该检查的三件事

1. `./scripts/sync_and_check.sh --check-only` 全过（含第 7 项跨文档同步）；
2. `python3 scripts/updf_checksum.py --selftest` 通过（CRC 实现没被改坏）；
3. `python3 scripts/awtk_bin2bin.py <任一 ui.bin> --check` 输出 byte-identical。
