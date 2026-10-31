# 车机固件美化（SGMW F410S）

对一套宝骏/五菱车机（SGMW F410S，MT8666P + Android 9）与独立仪表的
固件包做**只读**静态分析：还原系统架构、分区与升级链、仪表 HMI 的
资源格式，并评估二次开发/换肤的可行性。

> 所有结论都来自命令输出或文件内容；没有实证的写 `[推测]`，
> 解不开的集中在 [`docs/UNKNOWNS.md`](docs/UNKNOWNS.md)。

## 核心结论（TL;DR）

- **两个独立计算单元**：车机 = MT8666P/MT6771 + Android 9（A/B）；
  仪表 = AMT630HV100 + FreeRTOS。
- **仪表 HMI = AWTK C 应用 + ROMA 资源包**，不是 Android APK；
  UI `.bin`、样式 `.bin`、PNG/WAV/TTF 都在 ROMA 容器里。
- **仪表升级**：`instrument.zip` 内 `update.bin`（UPDF v3）+
  `mcuapp.bin`；包内的版本号三处互相矛盾（已如实记录，未修正）。
- **车机升级**：`TICE_*.zip` → `soc_vr_update.zip` → `payload.bin`
  （CrAU v2，13 分区，全部镜像 SHA-256 校验通过）+ 整车 MCU `fsl_app.s19`
  （S32K 类，UART `/dev/ttyS1` 刷写）。
- **仪表换图已打通**：UPDF 与 ROMA 头校验都是 **CRC-32/MPEG-2**
  （poly `0x04C11DB7`，非反射，init `0xFFFFFFFF`，xorout 0），
  `scripts/updf_checksum.py --fix` 已实测「改字节 → 重算 → 双校验 PASS」。
  **三处校验全部解出**（UPDF 文件头 / BANI 块 / ROMA 块，同一算法、不同校验域，
  修复顺序 BANI→ROMA→UPDF）。
- **整包重打已闭环**：`roma_repack.py` 原样重建 3/3 byte-identical（64 字节对齐、
  0xFF 填充），换文件后 UPDF 条目表与 total_size 自动同步；
  `build_instrument.py` 一条命令走完 改资源→重打 ROMA→重组 update.bin→修 CRC→重打 zip→生成 md5。
  三条路（换 PNG / 换开机动画 / 改 UI 布局）都能产出内部自洽的可刷包，**只剩实车验证**。
- **仪表 UI 布局也能改**：`scripts/awtk_bin2bin.py` 已实现 bin 读写往返，
  **10/10 个 UI `.bin` 与 3/3 样式表 byte-identical**，改控件位置/属性后重写可被重新解析。
  （AWTK 1.7–1.8，`widget_desc_t` 48 字节，见 `docs/analysis/T11b`、`T13`）
- **换整套皮肤仍限于「一套资源」**：ROMA 里只有 `assets/default/` 一套主题，
  改 PNG 换的是皮相，改 UI 树换的是骨架，但**不能同时存在两套可切换的皮肤**。
- **车机侧主题**：`/vendor/theme/{day,night}` 各 **13 个**，
  但**不是 RRO 叠加包**，而是同一应用的日/夜两套完整构建
  （各含 `classes.dex` 与 `resources.arsc`，无 `<overlay>` 元素）。
  要自制需平台签名 + 系统分区写入。镜像里唯一的真 RRO 是
  `vendor/overlay/SysuiDarkTheme/`（16 KB，只管 systemui 深色）。
- **仪表日夜配色**走 VHAL `INSTRUMENT_THEME`（仅 1=夜/2=日两态，
  改属性可逆——不落 MCU，ACC 循环即恢复）。

## 当前进度

| 项 | 状态 |
|---|---|
| 阶段 | **P0–P17 全部完成**（详见 [PROGRESS.md](PROGRESS.md)） |
| 未解问题 | 已解 **U-01/02/03/05/09/21/22**；剩 U-04(部分)、U-15、U-16、U-19、U-20 等 |
| 仪表换图/开场动画 | ✅ 三处校验全通（`--fix --all` 实测往返通过） |
| 仪表改布局 | ✅ **往返已通**（10/10 byte-identical，可改控件位置） |
| 车机主题 | ⚠️ 需平台签名，RRO 路径不成立 |
| 整包重打 | ✅ ROMA repack 3/3 byte-identical，端到端流水线可用 |
| 配置校验 | ✅ `--check-config` 能检出 partNumber/字段名问题 |
| 操作手册 | ✅ [`docs/WORKFLOW.md`](docs/WORKFLOW.md)（四场景 + 验证清单） |
| 实车验证 | ❌ 未做（无设备） |

详细阶段记录见 [`PROGRESS.md`](PROGRESS.md)，分析过程见
[`docs/analysis/`](docs/analysis/)，未解问题见 [`docs/UNKNOWNS.md`](docs/UNKNOWNS.md)。


## 目录导航

```
car-reverse/
├── README.md            本文件
├── PLAN.md              任务书（唯一任务来源）
├── PROGRESS.md          阶段进度与结论摘要
├── docs/
│   ├── INDEX.md         文档地图（先看这个）
│   ├── WORKFLOW.md      ★ 使用者入口：改仪表 UI 的操作手册
│   ├── ARCHITECTURE.md  系统架构 + 二次开发可行性矩阵
│   ├── FILESYSTEM.md    system/vendor 文件树
│   ├── APPS.md          94 个 APK 清单
│   ├── SERVICES.md      init 服务/属性/开机自启
│   ├── UPDF-FORMAT.md   仪表 UPDF v3 容器
│   ├── AWTK-UI.md       仪表 AWTK 控件树
│   ├── MCU.md           仪表显示模组 MCU
│   ├── OTA-FLOW.md      仪表/整车 OTA 流程
│   ├── RESOURCE-*.md    资源清单与三包差异
│   ├── PARTITIONS.md    payload 13 分区
│   ├── ANDROID-MANIFEST.md  1095 个 repo project
│   ├── ADB-COLLECTION-PLAN.md  ADB 只读采集计划（P6 已执行）
│   ├── ADB-QUICKSTART.md       接线后照着敲的速查
│   ├── analysis/        研究记录（T1–T17：怎么解出来的）
│   └── UNKNOWNS.md      未解问题 U-01…U-22
├── scripts/             可复现的解析脚本（Python 3）+ ADB 采集骨架
├── logs/                命令原始输出（本地，gitignore）
└── extracted/           解包产物（本地，gitignore，约 16 GB）
```

## 复现

依赖：Python 3.9+、`lz4`、`protobuf`、`7zz`（详见
[`docs/ENVIRONMENT.md`](docs/ENVIRONMENT.md)）。不需要 sudo、不挂载镜像。

> **要改仪表固件？先看 [docs/WORKFLOW.md](docs/WORKFLOW.md)**（面向使用者的操作手册：
> 换图标 / 改布局 / 换开机动画 / 完整出包 / 验证清单 / 失败排查）。

只读解析（分析用）：

```bash
cd car-reverse
python3 scripts/parse_updf.py      <update.bin> --json logs/updf.json
python3 scripts/roma_extract.py    <update.bin> --list
python3 scripts/roma_extract.py    <update.bin> --extract extracted/instrument/roma
python3 scripts/awtk_bin2tree.py   <home_window.bin>
python3 scripts/parse_payload.py   <payload.bin> --json logs/payload.json
python3 scripts/extract_payload.py <payload.bin> --outdir extracted/tice/images
python3 scripts/apk_info.py        <apk> --csv logs/apks.csv
```

改固件（写入副本，不碰原文件）：

```bash
# 三处校验（UPDF / BANI / ROMA）计算与修复
python3 scripts/updf_checksum.py   <update.bin> --all

# 换 ROMA 内的一个文件，并自动重排 offset、同步 UPDF 条目与三处 CRC
python3 scripts/roma_repack.py --replace <ROMA内路径> --with new.png \
        --in update.bin --out update_new.bin

# UI 控件树读写 / 改布局 / 改属性（往返 byte-identical 已验证）
python3 scripts/awtk_bin2bin.py <ui.bin> --check
python3 scripts/awtk_bin2bin.py <ui.bin> --set-layout '0/0/2' 100,50,300,80 --out ui_new.bin
python3 scripts/awtk_bin2bin.py <ui.bin> --set '0/0/2.name=NewName' --out ui_new.bin

# 一条命令出完整包（产出 out/update/ 下的 4 个文件）
python3 scripts/build_instrument.py --base update.bin --mcuapp mcuapp.bin \
        --replace assets/.../ADAS_ACCSetB.png=my_icon.png \
        --target-version V3.0.15 --out-dir ./out
```

`extracted/` 与 `logs/` 不入库；原始固件包始终**只读**，未做任何修改。

## 免责声明

本项目仅用于**学习、研究与合法范围内的二次开发**。
固件、镜像、APK、UI 资源及商标的版权归上汽通用五菱（SGMW）、
博泰（PATEO）及相关供应商所有。请勿用于商业分发、规避授权或
任何违法用途；刷写有变砖风险，后果自负。
