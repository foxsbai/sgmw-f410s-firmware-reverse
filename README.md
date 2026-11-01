# 车机固件分析（SGMW F410S）

> ## 🔒 本仓库已归档（只读）
>
> 这是**知识基线**，已于 2026-11-01 冻结在 commit `998ab50`，GitHub 仓库已设为
> **archived**：任何人都不能 push、不能开 issue/PR。
>
> **二次开发请到**：[`sgmw-f410s-mod`](https://github.com/foxsbai/sgmw-f410s-mod)
> （本地 `~/个人文件/车机项目/car-mod`）
>
> 若本基线确有**重大错误**（会导致误刷），需先在
> `car-mod/docs/baseline-issues/` 记录证据，再解除归档修正，
> 然后把新 commit 同步进 `car-mod/BASELINE.md`。

对一套宝骏/五菱车机（SGMW F410S：车机 MT8666P + Android 9，仪表 AMT630HV100 + FreeRTOS）
的固件包做**静态逆向**：还原系统结构、升级链路、仪表 HMI 的资源格式，
并把「改仪表 UI 并刷回去」做成了可用的工具链。

> 结论都有命令输出/文件内容支撑；没实证的标 `[推测]`。
> 未解问题集中在 [`docs/UNKNOWNS.md`](docs/UNKNOWNS.md)，
> 交接请看 [`docs/HANDOVER.md`](docs/HANDOVER.md)。

## 核心结论

**1. 两套独立系统**

| | 车机 | 仪表 |
|---|---|---|
| SoC | MT8666P（MT6771）+ Android 9（A/B） | AMT630HV100 + FreeRTOS |
| UI 技术 | Android 应用（`com.sgmw.lingos.*`） | **AWTK C 应用 + ROMA 资源包** |
| 升级包 | `TICE_*.zip` → `payload.bin`（CrAU v2，13 分区） | `instrument.zip`（UPDF v3） |

仪表不是 Android，它的 UI `.bin`、样式表、PNG/WAV/TTF 全在 ROMA 容器里。

**2. 已经能做什么（都实测过）**

| 能力 | 状态 | 工具 / 文档 |
|---|---|---|
| 换仪表 PNG、改 UI 控件位置/属性、等长替换开机动画帧 | ✅ | [`docs/WORKFLOW.md`](docs/WORKFLOW.md) |
| ROMA 重打包（原样重建 3/3 byte-identical，64 B 对齐） | ✅ | `scripts/roma_repack.py` / [T14](docs/analysis/T14-repack.md) |
| 三处校验重算（UPDF 头 / BANI / ROMA 头） | ✅ | `scripts/updf_checksum.py` / [T9](docs/analysis/T9-checksum.md)、[T12](docs/analysis/T12-bani-checksum.md) |
| UI `.bin` ↔ XML 往返（10/10 byte-identical） | ✅ | `scripts/awtk_bin2bin.py` / [T13](docs/analysis/T13-bin-roundtrip.md) |
| 一条命令产出完整 `update/` 包 | ✅ | `scripts/build_instrument.py` / [T14](docs/analysis/T14-repack.md) |
| 车机主题（日夜两套应用）替换 | ⚠️ 可行但需写 `/vendor` 分区 | [T21](docs/analysis/T21-theme-switch.md) |

**边界**：改的是「皮相」——PNG、布局、颜色。ROMA 里只有一套 `assets/default/`，
**不能同时存在两套可切换的皮肤**。

**3. 怎么刷进车（仪表）**

```
U盘根/update/  ← 放 update_config.txt + instrument.zip（只需这两个）
  → 车机「升级」页 → 点「仪表升级」
  → TCP 192.168.2.99:10003 → 192.168.2.100:10003
  → 帧 FF 5A FF A5 | cmd | sub | len | payload | FF A5 FF 5A
  → 1,024,000 字节/包，支持断点续传
  → 0–80% 传输 / 80–100% 仪表自装（车机侧 240 s 假进度条）
```

依据：[T24 协议](docs/analysis/T24-instrument-protocol.md)、[T25 U 盘路径](docs/analysis/T25-usb-upgrade.md)。
车机侧对 `ICsystem` 不做版本比较，**同版本甚至降级都能刷**（仪表端是否接受 `[未确定]`）。

**4. 关键数据**

| 项 | 值 |
|---|---|
| UPDF / BANI / ROMA 三处校验 | **CRC-32/MPEG-2**（poly `0x04C11DB7` 非反射、init `0xFFFFFFFF`、xorout 0）；修复顺序 BANI → ROMA → UPDF |
| ROMA 布局 | 16 B 头 + 72 B 条目 + 数据区；**64 字节对齐**、0xFF 填充 |
| UI `.bin` | magic `0x11221212`；`widget_desc_t` = 48 B（type[32] + 4×int32） |
| AWTK 版本 | **1.7–1.8 区间**（主推 1.8.x） |
| 仪表升级 | TCP，帧 `FF5AFFA5｜cmd｜sub｜len｜payload｜FFA5FF5A`，1 MB/包，MD5 校验 |
| 显示模组 MCU（mcuapp.bin） | front(512 B) + 16 B 头 + back；校验为 **zlib CRC-32**（不是 MPEG-2） |
| SoC↔显示 MCU | UART，帧 `55｜81 D6｜len｜cmd｜payload｜CRC16/MODBUS`，128 B/块 |
| 车机主题 | `/vendor/theme/{day,night}` 各 13 个**完整应用**（非 RRO），由 `com.qg.skin` 用 `addAssetPath` 当资源包加载 |

**5. 不能做什么**

- **换整套皮肤**：ROMA 只有一套主题，做不到"两套可切换"。
- **改车机系统应用**：`priv-app` 需要平台签名，私钥不在镜像里。
- **改 mcuapp 代码**：代码区编码性质已判（既非压缩也非加密），但**仍未解出**；
  front/back 结构已解，不是"文件缺一半"。
- **实车验证**：所有产出只保证包内部自洽（三处 CRC + 结构 + md5），**没有上车验证过**。

## 快速上手

| 我想…… | 去这里 |
|---|---|
| **改仪表图标/布局/开机动画** | [`docs/WORKFLOW.md`](docs/WORKFLOW.md)（含验证清单与失败排查） |
| **搞懂系统怎么跑** | [`docs/SYSTEM-DATAFLOW.md`](docs/SYSTEM-DATAFLOW.md)（三条链路 + 全景图） |
| **知道还缺什么** | [`docs/GAPS.md`](docs/GAPS.md)（本地可补 / 必须实车 / 拿不到） |
| **核对结论可信度** | [`docs/AUDIT.md`](docs/AUDIT.md)（23 条事实台账 + 单点事实审计） |
| **查某个问题解没解** | [`docs/UNKNOWNS.md`](docs/UNKNOWNS.md)（U-01…U-23） |
| **接手这个项目** | [`docs/HANDOVER.md`](docs/HANDOVER.md) |

## 当前进度

| 项 | 状态 |
|---|---|
| 阶段 | **P0–P25 全部完成**（详见 [PROGRESS.md](PROGRESS.md)） |
| 未解问题 | 已解 **U-01/02/03/05/07/09/10/16/21/22/23**；剩 U-04(部分)、U-06、U-08、U-14、U-15、U-17、U-18、U-19、U-20 |
| 仪表换图/开场动画 | ✅ 三处校验全通 |
| 仪表改布局 | ✅ 往返 10/10 byte-identical |
| 仪表升级路径 | ✅ **U 盘 → 车机 UI → TCP**（入口已由用户实机确认） |
| 整包重打 | ✅ ROMA repack 3/3 byte-identical，端到端流水线可用 |
| 配置校验 | ✅ 能检出 partNumber / 字段名问题 |
| 车机主题 | ✅ 机制已解（`com.qg.skin`），**不需要平台签名**，但需能写 `/vendor` |
| 操作手册 | ✅ [`docs/WORKFLOW.md`](docs/WORKFLOW.md) |
| 实车验证 | ❌ **唯一剩余项**（无设备） |

## 目录导航

```
car-reverse/
├── README.md            本文件
├── PROGRESS.md          阶段进度（P0–P25）
├── docs/
│   ├── HANDOVER.md      ★ 交接导读（30 秒版本 + 坑）
│   ├── WORKFLOW.md      ★ 操作手册（改 UI / 出包 / 刷入）
│   ├── SYSTEM-DATAFLOW.md ★ 三条链路 + 全景图
│   ├── GAPS.md          ★ 缺口与下一步
│   ├── AUDIT.md         一致性审计
│   ├── INDEX.md         文档地图（含分级）
│   ├── ARCHITECTURE.md  架构 + 二次开发可行性矩阵
│   ├── UNKNOWNS.md      未解问题 U-01…U-23
│   ├── UPDF-FORMAT.md / AWTK-UI.md / MCU.md   仪表细节
│   ├── OTA-FLOW.md / PARTITIONS.md            升级与分区
│   ├── FILESYSTEM.md / APPS.md / SERVICES.md  车机侧
│   └── analysis/        研究记录 T1–T25（怎么解出来的）
├── scripts/             可复现脚本（Python 3）+ 检查脚本
├── logs/                原始输出（gitignore）
└── extracted/           解包产物（gitignore）
```

## 复现

依赖：Python 3.9+、`lz4`、`protobuf`、`7zz`（详见 [`docs/ENVIRONMENT.md`](docs/ENVIRONMENT.md)）。
不需要 sudo、不挂载镜像。

只读解析（分析用）：

```bash
python3 scripts/parse_updf.py      <update.bin> --json logs/updf.json
python3 scripts/roma_extract.py    <update.bin> --list
python3 scripts/roma_extract.py    <update.bin> --extract extracted/instrument/roma
python3 scripts/awtk_bin2tree.py   <home_window.bin>
python3 scripts/parse_payload.py   <payload.bin> --json logs/payload.json
python3 scripts/extract_payload.py <payload.bin> --outdir extracted/tice/images
python3 scripts/apk_info.py        <apk> --csv logs/apks.csv
```

改固件（全部在副本上做，原始包只读）：

```bash
# 三处校验计算与修复
python3 scripts/updf_checksum.py <update.bin> --all

# 换 ROMA 内一个文件（自动重排 offset、同步 UPDF 条目、修三处 CRC）
python3 scripts/roma_repack.py --replace <ROMA内路径> --with new.png \
        --in update.bin --out update_new.bin

# UI 控件树读写
python3 scripts/awtk_bin2bin.py <ui.bin> --check
python3 scripts/awtk_bin2bin.py <ui.bin> --set-layout '0/0/2' 100,50,300,80 --out ui_new.bin
python3 scripts/awtk_bin2bin.py <ui.bin> --set '0/0/2.name=NewName' --out ui_new.bin

# 一条命令出完整包（产物在 out/update/）
python3 scripts/build_instrument.py --base update.bin --mcuapp mcuapp.bin \
        --replace assets/.../ADAS_ACCSetB.png=my_icon.png \
        --target-version V3.0.15 --out-dir ./out
```

`extracted/` 与 `logs/` 不入库；原始固件包始终**只读**。

## 免责声明

本项目仅用于**学习、研究与合法范围内的二次开发**。
固件、镜像、APK、UI 资源及商标的版权归上汽通用五菱（SGMW）、
博泰（PATEO）及相关供应商所有。请勿用于商业分发、规避授权或
任何违法用途；刷写有变砖风险，后果自负。
