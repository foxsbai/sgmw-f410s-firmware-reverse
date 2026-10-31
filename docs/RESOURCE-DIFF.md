# v1_06 vs v1_09 资源差异

> 对比对象：
> - A = `extracted/instrument/v1_06/roma`（来自 `仪表盘/instrument.zip`，声明 `SW:V1.09`）
> - B = `extracted/instrument/v1_09/roma`（来自 `仪表盘V1.09/instrument.zip`，声明 `SW:V1.06`）
>
> 目录代号与实际版本声明的错位见 `docs/OTA-FLOW.md`；本文只谈资源内容。
> 工具：`scripts/diff_roma.py`，原始输出 `logs/P1-roma-diff-v106-v109.log`。

## 0. 先读这条：这不是"旧版 vs 新版"

P1 后续从 `mcuapp.bin` 与 UPDF 头拿到了决定性证据（见 `docs/MCU.md` §1）：

| 项 | v1_06 包 | v1_09 包 |
|---|---|---|
| UPDF 头 0x10 | `HV10410S` | `HV10411S` |
| mcuapp 机型串 | `F410S 8.8 INCH EV/PHEV` | `F411S 8.8 INCH EV/PHEV` |
| mcuapp 身份串 | `410S00600HA0140002F410S--SBH--26154258` | `Z410S00600HA0240003F411S--SBH--27139674` |

**两个包服务的是 F410S / F411S 两个硬件变体，不是同一硬件的先后两版。**
因此下面所有"新增/删除"首先应理解为**变体间差异**；在这些差异里，
F411S 一侧同时带有更新的 UI 功能集（城市驾驶、DTLCS、1% 电量条等），
但不能据此断定"F410S 没有软件更新，只是资源弱"。

## 1. 总量

| 项 | v1_06 | v1_09 |
|---|---:|---:|
| ROMA 文件数 | 558 | **846** |
| 数据总量 | 14.48 MB | **37.81 MB** |
| 仅本方有 | 241 | **529** |
| 共有 | 317 | 317 |
| 共有但内容变化 | — | 289 |
| 共有且字节相同 | — | 28 |
| 净字节变化 | — | **+24 611 941** |

## 2. v1_09 新增的 529 个文件

| 前缀/类别 | 数量 | 说明 |
|---|---:|---|
| `ChargingBatBar_G*` | 101 | 充电电量条，G 色，编号 0–100 |
| `ChargingBatBar_R*` | 101 | 充电电量条，R 色，编号 0–100 |
| `EngyFlwBatBar_G*` | 101 | 能量流电池条，G 色，编号 0–100 |
| `EngyFlwAni{1,2,3,5,6,12}_*` | 132 | 6 组动画，每组 22 帧 |
| `ADAS_*` | 22 | 新 ADAS 资源，见下 |
| `LightNotOffCarDoor*` | 8 | 车门未关灯提示 |
| `DrivingBg*` | 6 | 新行车背景（OneLane / ThreeLane） |
| `LightNotOffCar*` | 6 | 车灯未关提示 |
| `DriveModeICON*` | 5 | 驾驶模式图标 |
| `NomCarTurnLeft/Right*` | 8 | 转向灯新帧 |
| `Poppins_*.ttf` | 3 | **字体家族整体更换** |
| 其他（Motormeter/ChargingBg/ChrgPower/…） | 多个 | 见 CSV |

**新 ADAS 功能图标（v1_09 独有）：**

`ADAS_CityDrivingB/G/P`（城市驾驶三色）、`ADAS_OneLaneDTLCStsL/R`（单车道 DTLCS）、
`ADAS_ThreeLaneDTLCStsL/R`（三车道 DTLCS）、`ADAS_AutoHighLowBeamY`、
`ADAS_LaneDepartureG`、`ADAS_Popups54/79` 与 `ADAS_PopupsR54/79`（新弹窗编号）、
`ADAS_Popups_DrTakovRqstICON/79`。

其中 `ADAS_OneLaneDTLCStsL/R` 为 37 810 / 59 084 字节，是新增资源里最大的单图。

**充电/能量条编号 0–100（各 101 张）**意味着 SOC 显示粒度从"分段"升级为 **1% 一帧**。
每张 109 160 字节，是本次体积膨胀的主要原因（303 张 × 109 KB ≈ 32 MB）。

## 3. v1_06 独有的 241 个文件

| 前缀/类别 | 数量 | 说明 |
|---|---:|---|
| `EngyFlwAni*` | 72 | 旧能量流动画帧 |
| `SubpageNum*` | 22 | 旧子页页码图 |
| `DriveModeBg*` | 20 | 旧驾驶模式背景（ECO/Prs/Spt/Std × EV/HPEV/PHEV） |
| `ADAS_*` | 18 | 旧 ADAS 资源（`DTLCStsL/R`、`DrvDirL_1/2`、`Popups48/76`、`RCWlight`、`SpdLimit`） |
| `LightNotOffCarDoor*` | 16 | 旧车门提示帧 |
| `EngyFlwBg*` | 14 | 旧能量流背景 |
| `Montserrat_*.ttf` | 3 | 旧正文字体 |
| 其他（BgDrivingAdorn/ChargingBattery/ERICON/Gear/…） | 多个 | 见 `logs/P1-roma-diff-v106-v109.log` |

**字体替换：** `Montserrat_Light/Regular/Semi_Bold` → `Poppins_Light/Medium/Regular`。
旧包 3 个字体共约 317 KB，新包 3 个约 475 KB；`default.ttf` 也从 9 315 064
增至 9 340 704 字节（+25 640）。

## 4. 同名但内容变化的 289 个文件

变化集中在：

| 组 | 数量 | 表现 |
|---|---:|---|
| `radar_{D,R}{G,R,Y}*` | 72 | 雷达距离/颜色图整体重绘 |
| `ADAS_TimeGap*` | 4 | 时距图 |
| `ADAS_CtrlVehR*` | 2 | 自车图 |
| `ChargingCar_EV/PHEV*` | 2 | 充电车辆图（尺寸变化最大：-25 949 / -25 569 字节） |
| `EngyFlwCarMod*` | 2 | 能量流车模 |
| `Gear_{D,N,P,R}*` | 8 | 档位图 |
| `SubpageNum{2,3,4}_*` | 22 | 子页页码 |
| `TirePressure_*` | 多 | 胎压车图（+20 454 / +15 826 字节） |
| `BatterySoc_*` / `FuelOil_*` | 多 | 电量/油量图标 |
| `Bg_MaskAlarm{Blue,Red}` | 2 | 报警遮罩由 547 字节涨到约 21 KB（高清化） |
| `ADAS_Lane{Solid,Dotted}Line{L,R}G` | 4 | 车道线由 2.6–3.6 KB 涨到 27–29 KB（高清/新绘制） |
| `NomCar.png` | 1 | 13 271 → 31 045 字节 |
| `ADAS_RCWbg.png` | 1 | 510 → 14 196 字节 |

**未变的 28 个**包括 `assets/__assets_default.inc`、`PWR_*` 5 张、`Transp.png` 等。
资源注册文件 `.inc` 两版完全相同，说明它是通用模板，不随资源清单变化。

## 5. UI 二进制结构差异（重要）

| 版本 | `raw/ui/` 内容 |
|---|---|
| v1_06 | `home_page.bin`(99 B, 1 控件)、`driving_page.bin`(47 700 B, 304 控件)、`IgOff_page.bin`(10 046 B, 60 控件)、`upgrade_page.bin`(2 077 B, 14 控件) |
| v1_09 | `home_window.bin`(61 106 B, 386 控件)、`upgrade_window.bin`(2 192 B, 14 控件) |

v1_09 把 v1_06 的**三个页面合并进一个 `home_window`**（内含 `driving_page` /
`igoff_page` / `charging_page` / `retain_page` 四个 `pages` 子页），
并新增了 `charging_page`。这不仅是资源换皮，**页面组织方式也改了**。
两版 `.bin` 的二进制格式相同（magic `0x11221212`，解析器均能精确吃满）。

## 6. 结论

1. 两个包是 **F410S / F411S 两个硬件变体**（见 §0），差异首先是机型差异；
   F411S 一侧（v1_09 包）同时带更新功能：城市驾驶、单车道/三车道 DTLCS、
   1% 粒度电量条、新弹窗、新字体、新页面组织。
2. 体积从 14.5 MB 涨到 37.8 MB，**80% 来自 303 张 1% 粒度电量条**。
3. 两版资源**不是增量关系**：字体、ADAS 图标、能量流动画、页码图都做了替换，
   不能用"补几张图"的方式从一版升到另一版。
4. `instrument_versions.txt` 的声明与实际内容相反（见 OTA-FLOW.md），
   **不能拿版本文本判断哪份更新，只能看内容指纹与硬件串**。
