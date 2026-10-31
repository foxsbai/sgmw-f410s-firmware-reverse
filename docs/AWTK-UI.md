# AWTK 仪表盘 UI 逆向

> 对象：`extracted/instrument/v1_09/roma/assets/default/raw/`
> 工具：`scripts/awtk_bin2tree.py`（UI `.bin`）、`scripts/awtk_style2tree.py`（样式 `.bin`）
> 结论均由脚本逐字节校验，三个二进制均"消耗字节 == 文件大小"，无残留、无越界。

## 1. 结论摘要

| 项 | 结论 |
|---|---|
| UI 框架 | AWTK（ZLG 开源嵌入式 GUI），应用为 C 程序，资源走 ROMA 包 |
| 界面分辨率 | `home_pages` 1280×480 |
| 主界面 | `home_window.bin`，61 106 字节，**386 个控件** |
| 升级界面 | `upgrade_window.bin`，2 192 字节，14 个控件 |
| 全局样式 | `styles/default.bin`，32 156 字节，**187 条 (控件类型, 状态, 样式) 条目 + 188 条属性记录** |
| 数据绑定 | `.bin` 内**没有** `v-data:*` 之类绑定属性；只有静态初始值。车辆信号与控件的对应关系由 C 代码按**控件名**查表完成 |
| 资源格式 | 822 PNG / 16 WAV / 4 TTF / 2 UI-BIN / 1 STYLE-BIN / 1 文本 |

## 2. 二进制 UI 格式（已独立逆向并验证）

```
u32  magic = 0x11221212
widget :=
    char type[32]            控件类型，NUL 补齐
    u32  x, y, w, h          布局（像素；布局型控件可能为 0，由父容器排布）
    (key\0 value\0)*         属性键值对（全部明文 UTF-8）
    \0                       属性表结束（单字节空键）
    widget*                  子控件
    \0                       子控件表结束（单字节空类型）
文件顶层 = 1 个根控件。
```

验证方式：解析器从偏移 4 开始递归，最终 `pos == len(file)`。
`home_window.bin` 61 106/61 106、`upgrade_window.bin` 2 192/2 192、
v1_06 的 4 个 `.bin`（10 046 / 47 700 / 99 / 2 077）也全部精确吃完，
说明**该格式在两个固件版本间未变**。

属性值示例：

- `self_layout = default(x=0,y=0,w=100%,h=100%)` —— 百分比布局
- `style:normal:bg_color = #000000`、`style:normal:font_size = 35`
- `image = DrivingBg2`、`draw_type = default`、`visible = true`、`value = 0`

## 3. 主界面结构

### 3.1 顶层页面树

```
window home_window
└── pages home_pages (1280×480)
    ├── view driving_page      （行车页，10 个子视图）
    ├── view igoff_page        （点火关闭页，3 个子视图）
    ├── view charging_page     （充电页，4 个子视图）
    └── view retain_page       （空，预留）
```

`driving_page` 的 10 个子视图：

| 控件名 | 位置/尺寸 | 子控件数 | 含义 |
|---|---|---:|---|
| `DrivingBg` | 0,0 1280×480 | 0 | 行车背景 |
| `Bg_MaskAlarm` | 0,0 1280×55 | 0 | 顶部报警遮罩 |
| `radar_DgearUp` | 0,90 1280×390 | 13 | 前进挡（上）雷达视图 |
| `DrivingBgAdorn_B` | 0,424 1280×56 | 0 | 底部装饰条 |
| `radar_DgearDown` | 0,90 1280×390 | 23 | 前进挡（下）雷达视图 |
| `radar_Rgear` | 412,90 454×390 | 17 | 倒挡雷达视图 |
| `subpages_view` | 0,0 640×480 | 2 | 子页（EV/PHEV/胎压等） |
| `Misc_view` | 0,0 1280×480 | 20 | 杂项（灯光、档位、里程等） |
| `ICON_view` | 0,0 1280×480 | 58 | 全车图标位 |
| `Popups_view` | 0,0 1280×480 | 13 | 弹窗层 |

`charging_page`：`ChargingBg` + `ChargeStatus_view`(23) + `Chg_ICON_view`(17) + `Chg_Popups_view`(3)。
`igoff_page`：`IGOFFBg`(15) + `IGOFF_ICON_view`(14) + `IgOff_Popups_view`(3)。

### 3.2 控件类型统计（home_window）

| 类型 | 数量 |
|---|---:|
| image | 222 |
| label | 120 |
| view | 31 |
| image_animation | 6 |
| progress_bar | 4 |
| pages | 2 |
| window | 1 |
| **合计** | **386** |

### 3.3 控件命名分组（命名即功能分区）

| 前缀 | 数量 | 代表控件 |
|---|---:|---|
| `ADAS_` | 41 | `ADAS_LaneL/R`、`ADAS_TgtTypeCar/Truck/Rider/Walker/Cone/Bus/Unk`、`ADAS_TimeGap`、`ADAS_RCWbg`、`ADAS_OneLaneDTLCStsL/R`、`ADAS_ThreeLaneDTLCStsL/R`、`ADAS_CtrlVeh`、`ADAS_DrvDir`、`ADAS_DrvDir_dis`、`ADAS_DrvDir_name` |
| `radar_` | 40 | `radar_D1..D12`、`radar_R1..R12`、`radar_DgearUp/Down`、`radar_Rgear`、`radar_DUnityUp/Down`、`radar_*test` |
| `PHEV_` | 30 | `PHEV_Trip_data`、`PHEV_ODO_data`、`PHEV_HEVODO_data`、`PHEV_EVODO_data`、`PHEV_AvgFuelConsp_data`、`PHEV_AvgEngConsp_data` |
| `NomCar` | 19 | `NomCar`、`NomCarDoorLeftF/Rear`、`NomCarTurnLeft/Right`、`NomCarBrakeB/H`、`NomCarLowBeam/HighBeam`、`NomCarReversingLight`、`NomCarRearFog` |
| `TirePressure_` | 13 | `TirePressure_LF/LR/RF/RR` + 各自 `data`/`unit`、`TirePressure_Car` |
| `EngyFlw` | 13 | `EngyFlwCarMod`、`EngyFlwAni1/2/3/5/6/12`、`EngyFlwEngine`、`EngyFlwBatSoc_dat` |
| `EV_` | 12 | `EV_AvgBatConsp_data`、`EV_Trip_data`、`EV_ODO_data` |
| `TireTemp_` | 8 | `TireTemp_LF/LR/RF/RRdata` |
| `Charging` | 5 | `ChargingBg`、`ChargingCar`、`ChargingBatBar`、`ChargingSOC_dat/unit` |
| `DrivingBg` | 4 | `DrivingBg_OneLane`、`DrivingBg_ThreeLane`、`DrivingBgAdorn_B` |
| `Popups` | 1 | `Popups_view` |

其余 199 个控件使用功能名（`subpages_view`、`Misc_view`、`ICON_view`、`radar_D9` 之外的
`SOC`/`FuelOil`/`DriveMode`/`Light` 等），完整清单见附录树。

### 3.4 数据字段（绑定契约定名）

UI 里没有绑定属性，但控件名严格遵循 `<信号>_data` / `<信号>_unit` / `<信号>_text` 约定。
可以从名字直接读出车辆信号表：

| 信号域 | 数据控件名 | 单位控件 | 静态初值 |
|---|---|---|---|
| 平均电耗 EV | `EV_AvgBatConsp_data` | `EV_AvgBatConsp_unit`(kW·h/100km) | 0.0 |
| 小计里程 EV | `EV_Trip_data` | `EV_Trip_unit`(km) | 0.0 |
| 总里程 EV | `EV_ODO_data` | `EV_ODO_unit`(km) | 0 |
| 平均电耗 PHEV | `PHEV_AvgBatConsp_data` | `PHEV_AvgBatConsp_unit` | 0.0 |
| 平均油耗 PHEV | `PHEV_AvgFuelConsp_data` | `PHEV_AvgFuelConsp_unit`(L/100km) | 0.0 |
| 综合能耗 PHEV | `PHEV_AvgEngConsp_data` | `PHEV_AvgEngConsp_unit`(L/100km) | 0.0 |
| HEV/EV 里程 | `PHEV_HEVODO_data` / `PHEV_EVODO_data` | `_unit` | 0 |
| 胎压 ×4 | `TirePressure_{LF,LR,RF,RR}data` | `_unit`(kPa) | 0 |
| 胎温 ×4 | `TireTemp_{LF,LR,RF,RR}data` | `_unit` | 0 |
| 电池 SOC | `ChargingSOC_dat` | `ChargingSOC_unit` | — |
| 能量流 SOC | `EngyFlwBatSoc_dat` | — | 0 |
| 前/后/左/右雷达距离 | `radar_{D,R}{F,R}test` | `_unit`(cm) | 0 |
| ADAS 目标/车道 | `ADAS_*` image 控件 | — | 由 C 代码切图 |
| ADAS 导航 | `ADAS_DrvDir_name`(道路名) / `ADAS_DrvDir_dis`(距离) | — | `BeiQue Road` / `0m` |

> **对二次开发的含义**：只改 `.bin` 可以移动/换图/改字号、改静态文案，
> **但不能新增或重绑车辆信号**——信号更新逻辑在 C 代码里，按控件名查找。
> 想改信号映射必须改 C 并重新编译固件。

## 4. 升级界面（upgrade_window）全树

```
window upgrade_window (1280×480, bg #000000)
├── image UpgradeBg (0,0 1280×480) image=DrivingBg2
├── view upgrading (290,90 700×300) visible=true
│   ├── label progress_text   (250,100 200×50)  text=系统升级中        size=35
│   ├── label progress_dat    (243,27 110×84)   text=0                 size=84 Poppins_Regular
│   ├── label progress_unit   (360,65 19×32)    text=%                 size=32
│   ├── progress_bar progress_bar (50,177 600×10) bg=UpgradeBar_bgimg fg=UpgradeBar_fgimg
│   └── label progress_remind (147,215 406×42)  text=升级过程中，请勿断电以及任何操作
├── view upgrade_success (490,140 300×200) visible=false
│   ├── image UpSucc_ICON (90,15 120×120)
│   └── label UpSucc_text (50,140 200×50) text=升级成功
└── view upgrade_fail (490,140 300×200) visible=false
    ├── image UpFail_ICON (90,15 120×120)
    └── label UpFail_text (23,140 253×50) text=升级失败，系统将重启
```

三个 `view` 互斥显示：升级中 / 成功 / 失败。

## 5. 全局样式表 `styles/default.bin`

### 5.1 格式（已验证吃满 32 156 字节）

```
头部 16 字节:
  +0x00 u32 magic          = 0xfafbfcfd
  +0x04 u32                = 0
  +0x08 u32 record_count   = 188
  +0x0C u32 data_offset    = 0x497c
+0x10 32 字节槽: 默认状态名 "normal"
+0x30 32 字节槽: 默认样式名 "default"
+0x50 起 187 条条目，每条 100 字节:
  char widget_type[32]
  u32  data_offset
  char state[32]
  char style_name[32]
+0x495c 残留 1 个 32 字节 "window" 类型槽（无 offset，原因不明 → UNKNOWNS）
+0x497c 起 188 条属性记录:
  u32 prop_count
  prop_count × { u8 type(=0x07); u8 key_len(含 NUL); u16 value_len; key; value }
  4 字节值: color 属性为 RGBA；其余为 int/float；字符串值以 NUL 结尾。
```

统计：187 条条目覆盖 51 种控件类型、19 种状态；143 条为 `style=default`，
另有 `combobox_down` / `scroll_*` / `spinbox_*` / `scroll_bar` / `img` / `scrollable`。
未引用记录 1 条（`@0x497c`，即全局默认样式：bg `#F4F4F4`、border `#C2C2C2`、
text `#444444`、round_radius 4）。

### 5.2 完整条目表

见下节（由 `scripts/awtk_style2tree.py --md` 生成）。

## 6. AWTK 版本判定（任务 B）

**结论：固件中没有任何 AWTK 版本字符串，无法确定精确版本号；只能给出候选区间。**

证据：

- ROMA 内唯一文本文件 `assets/__assets_default.inc` 是 AWTK 资源注册模板，
  含 `assets_manager_preload`、`ASSET_TYPE_STYLE`、`tk_init_assets`，但**无版本宏**。
- 主固件（UPDF 内 0x40000 块）含 AWTK 源码路径
  `F:\AllProject\F710C\...\lib\awtk\awtk\src\...`，共出现
  `awtk_global.c`、`ui_loader_xml.c`、`assets_manager.c`、`window_manager.c`、
  `self_layouter_menu.c`、`canvas_offline.inc`、`mem_pool.h` 等文件，但**无版本号**。
- 固件里出现的 `1.2.8` / `1.6.37` 分别是 **zlib** 与 **libpng** 的版本串，与 AWTK 无关。
- 命中的特性（`assets_manager_preload`、`canvas_offline`、`self_layouter_menu`、
  `file_browser`、`candidates`、`WITH_VGCANVAS`/Nanovg）当时推断是"1.5 之后的较新分支"，
  候选区间 1.5.x–1.8.x `[推测]`。
  > **T11 更正**：后续用断言签名与源码文件集合定论为 **1.7–1.8 区间**，
  > 旧的 1.5.x 候选已作废。见 `docs/analysis/T11-awtk-version.md` 与 U-05。

对工具链复用（`bin2xml` / `xml_to_bin`）的影响：

- `.bin` 格式魔数 `0x11221212` 与 AWTK `ui_loader_bin` 一致，且两个固件版本格式相同，
  说明该格式稳定；官方工具链**大概率可直接读**。
- 但 `bin2xml` 的**属性覆盖范围随版本变化**，用不匹配的版本可能丢属性。
  必须从与该固件同源的 AWTK 分支构建（源码不在包内，需向 Tier1/供应商索取）。
- 结论：**需验证**。判定方法：用候选版本各构建一次 `bin2xml`，对
  `home_window.bin` 反编译后再 `xml_to_bin`，比较字节级一致性与属性完整度。

## 7. 复现命令

```bash
python3 scripts/awtk_bin2tree.py extracted/instrument/v1_09/roma/assets/default/raw/ui/home_window.bin \
        --json logs/P1-home_window-tree.json
python3 scripts/awtk_bin2tree.py extracted/instrument/v1_09/roma/assets/default/raw/ui/upgrade_window.bin
python3 scripts/awtk_style2tree.py extracted/instrument/v1_09/roma/assets/default/raw/styles/default.bin \
        --md logs/P1-style-default.md
```

## 附录 A：样式表完整条目

| # | 控件类型 | 状态 | 样式名 | 数据偏移 | 属性 |
|---:|---|---|---|---|---|
| 1 | button | disable | default | 0x49ce | `bg_color` = #F4F4F466<br>`border_color` = #C2C2C266<br>`round_radius` = 4 (0x00000004)<br>`text_color` = #44444466 |
| 2 | button | focused | default | 0x4a20 | `bg_color` = #F4F4F4<br>`border_color` = #338FFF<br>`round_radius` = 4 (0x00000004)<br>`text_color` = #444444 |
| 3 | button | over | default | 0x4a72 | `bg_color` = #338FFF<br>`border_color` = #338FFF<br>`round_radius` = 4 (0x00000004)<br>`text_color` = #FFFFFF |
| 4 | button | pressed | default | 0x4ac4 | `bg_color` = #1971DD<br>`border_color` = #1971DD<br>`round_radius` = 4 (0x00000004)<br>`text_color` = #FFFFFF |
| 5 | button | normal | combobox_down | 0x4b16 | `bg_color` = #F2F2F2<br>`border_color` = #FFFFFF<br>`icon` = 'arrow_down_n' |
| 6 | button | disable | combobox_down | 0x4b56 | `bg_color` = #F2F2F266<br>`border_color` = #C2C2C266<br>`icon` = 'arrow_down_d' |
| 7 | button | over | combobox_down | 0x4b96 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_down_o' |
| 8 | button | pressed | combobox_down | 0x4bd6 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_down_p' |
| 9 | button | normal | scroll_down | 0x4c16 | `bg_color` = #F2F2F2<br>`icon` = 'arrow_down_n' |
| 10 | button | disable | scroll_down | 0x4c41 | `bg_color` = #F2F2F266<br>`border_color` = #C2C2C266<br>`icon` = 'arrow_down_d' |
| 11 | button | over | scroll_down | 0x4c81 | `bg_color` = #F2F2F2<br>`icon` = 'arrow_down_o' |
| 12 | button | pressed | scroll_down | 0x4cac | `bg_color` = #F2F2F2<br>`icon` = 'arrow_down_p' |
| 13 | button | normal | scroll_left | 0x4cd7 | `bg_color` = #F2F2F2<br>`icon` = 'arrow_left_n' |
| 14 | button | disable | scroll_left | 0x4d02 | `bg_color` = #F2F2F266<br>`icon` = 'arrow_left_d' |
| 15 | button | over | scroll_left | 0x4d2d | `bg_color` = #F2F2F2<br>`icon` = 'arrow_left_o' |
| 16 | button | pressed | scroll_left | 0x4d58 | `bg_color` = #F2F2F2<br>`icon` = 'arrow_left_p' |
| 17 | button | normal | scroll_right | 0x4d83 | `bg_color` = #F2F2F2<br>`icon` = 'arrow_right_n' |
| 18 | button | disable | scroll_right | 0x4daf | `bg_color` = #F2F2F266<br>`icon` = 'arrow_right_d' |
| 19 | button | over | scroll_right | 0x4ddb | `bg_color` = #F2F2F2<br>`icon` = 'arrow_right_o' |
| 20 | button | pressed | scroll_right | 0x4e07 | `bg_color` = #F2F2F2<br>`icon` = 'arrow_right_p' |
| 21 | button | normal | scroll_up | 0x4e33 | `bg_color` = #F2F2F2<br>`icon` = 'arrow_up_n' |
| 22 | button | disable | scroll_up | 0x4e5c | `bg_color` = #F2F2F266<br>`icon` = 'arrow_up_d' |
| 23 | button | over | scroll_up | 0x4e85 | `bg_color` = #F2F2F2<br>`icon` = 'arrow_up_o' |
| 24 | button | pressed | scroll_up | 0x4eae | `bg_color` = #F2F2F2<br>`icon` = 'arrow_up_p' |
| 25 | button | normal | spinbox_down | 0x4ed7 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_down_n' |
| 26 | button | disable | spinbox_down | 0x4f17 | `bg_color` = #F2F2F266<br>`border_color` = #C2C2C266<br>`icon` = 'arrow_down_d' |
| 27 | button | over | spinbox_down | 0x4f57 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_down_o' |
| 28 | button | pressed | spinbox_down | 0x4f97 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_down_p' |
| 29 | button | normal | spinbox_left | 0x4fd7 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_left_n' |
| 30 | button | disable | spinbox_left | 0x5017 | `bg_color` = #F2F2F266<br>`border_color` = #C2C2C266<br>`icon` = 'arrow_left_d' |
| 31 | button | over | spinbox_left | 0x5057 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_left_o' |
| 32 | button | pressed | spinbox_left | 0x5097 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_left_p' |
| 33 | button | normal | spinbox_right | 0x50d7 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_right_n' |
| 34 | button | disable | spinbox_right | 0x5118 | `bg_color` = #F2F2F266<br>`border_color` = #C2C2C266<br>`icon` = 'arrow_right_d' |
| 35 | button | over | spinbox_right | 0x5159 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_right_o' |
| 36 | button | pressed | spinbox_right | 0x519a | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_right_p' |
| 37 | button | normal | spinbox_up | 0x51db | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_up_n' |
| 38 | button | disable | spinbox_up | 0x5219 | `bg_color` = #F2F2F266<br>`border_color` = #C2C2C266<br>`icon` = 'arrow_up_d' |
| 39 | button | over | spinbox_up | 0x5257 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_up_o' |
| 40 | button | pressed | spinbox_up | 0x5295 | `bg_color` = #F2F2F2<br>`border_color` = #C2C2C2<br>`icon` = 'arrow_up_p' |
| 41 | button | normal | default | 0x52d3 | `bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`fg_color` = #444444<br>`text_color` = #444444 |
| 42 | calibration_win | normal | default | 0x5321 | `bg_color` = #FAFAFA<br>`text_color` = #444444 |
| 43 | candidates | normal | default | 0x5349 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'check_n' |
| 44 | check_button | disable | default | 0x5381 | `icon_at` = 1 (0x00000001)<br>`text_color` = #44444466<br>`icon` = 'check_d' |
| 45 | check_button | disable_of_checked | default | 0x53b9 | `icon_at` = 1 (0x00000001)<br>`text_color` = #44444466<br>`icon` = 'check_checked_d' |
| 46 | check_button | focused | default | 0x53f9 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'check_f' |
| 47 | check_button | focused_of_checked | default | 0x5431 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'check_checked_f' |
| 48 | check_button | normal_of_checked | default | 0x5471 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'check_checked_n' |
| 49 | check_button | over | default | 0x54b1 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'check_o' |
| 50 | check_button | over_of_checked | default | 0x54e9 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'check_checked_o' |
| 51 | check_button | pressed | default | 0x5529 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'check_p' |
| 52 | check_button | pressed_of_checked | default | 0x5561 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'check_checked_p' |
| 53 | check_button | normal | default | 0x55a1 | `border_color` = #C2C2C2 |
| 54 | color_component | has_value | default | 0x55ba | `has_value` = 1 (0x00000001) |
| 55 | color_picker | normal | default | 0x55d0 | `border_color` = #C2C2C2 |
| 56 | color_tile | disable | default | 0x55e9 | `border_color` = #C2C2C266 |
| 57 | color_tile | focused | default | 0x5602 | `border_color` = #338FFF |
| 58 | color_tile | normal | default | 0x561b | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 59 | combo_box | disable | default | 0x56b7 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F766<br>`border_color` = #C2C2C266<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #44444466 |
| 60 | combo_box | empty | default | 0x5753 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 61 | combo_box | empty_focus | default | 0x57ef | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #338FFF<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 62 | combo_box | empty_over | default | 0x588b | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 63 | combo_box | error | default | 0x5927 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #FF0000<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 64 | combo_box | focused | default | 0x59c3 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #338FFF<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 65 | combo_box | normal | default | 0x5a5f | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 66 | combo_box_ex | disable | default | 0x5afb | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F766<br>`border_color` = #C2C2C266<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #44444466 |
| 67 | combo_box_ex | empty | default | 0x5b97 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 68 | combo_box_ex | empty_focus | default | 0x5c33 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #338FFF<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 69 | combo_box_ex | empty_over | default | 0x5ccf | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 70 | combo_box_ex | error | default | 0x5d6b | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #FF0000<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 71 | combo_box_ex | focused | default | 0x5e07 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #338FFF<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 72 | combo_box_ex | normal | default | 0x5ea3 | `icon_at` = 1 (0x00000001)<br>`bg_color` = #FFFFFF<br>`text_color` = #444444 |
| 73 | combo_box_item | disable | default | 0x5edb | `icon_at` = 1 (0x00000001)<br>`bg_color` = #F4F4F466<br>`text_color` = #44444466 |
| 74 | combo_box_item | disable_of_checked | default | 0x5f13 | `icon_at` = 1 (0x00000001)<br>`bg_color` = #F4F4F466<br>`text_color` = #44444466 |
| 75 | combo_box_item | focused | default | 0x5f4b | `icon_at` = 1 (0x00000001)<br>`bg_color` = #1296DB<br>`text_color` = #FFFFFF |
| 76 | combo_box_item | focused_of_checked | default | 0x5f83 | `icon_at` = 1 (0x00000001)<br>`bg_color` = #338FFF<br>`text_color` = #FFFFFF |
| 77 | combo_box_item | normal_of_checked | default | 0x5fbb | `icon_at` = 1 (0x00000001)<br>`bg_color` = #338FFF<br>`text_color` = #FFFFFF |
| 78 | combo_box_item | over | default | 0x5ff3 | `icon_at` = 1 (0x00000001)<br>`bg_color` = #1971DD<br>`text_color` = #FFFFFF |
| 79 | combo_box_item | over_of_checked | default | 0x602b | `icon_at` = 1 (0x00000001)<br>`bg_color` = #1971DD<br>`text_color` = #FFFFFF |
| 80 | combo_box_item | pressed | default | 0x6063 | `icon_at` = 1 (0x00000001)<br>`bg_color` = #338FFF<br>`text_color` = #FFFFFF |
| 81 | combo_box_item | pressed_of_checked | default | 0x609b | `icon_at` = 1 (0x00000001)<br>`bg_color` = #338FFF<br>`text_color` = #FFFFFF |
| 82 | combo_box_item | normal | default | 0x60d3 | `bg_color` = #FFFFFF<br>`border_color` = #C2C2C2 |
| 83 | dialog | normal | default | 0x60fd | `text_color` = #444444 |
| 84 | digit_clock | normal | default | 0x6114 | `bg_color` = #9E9E9E |
| 85 | dragger | over | default | 0x6129 | `bg_color` = #9E9E9E |
| 86 | dragger | pressed | default | 0x613e | `bg_color` = #9E9E9E |
| 87 | dragger | normal | scroll_bar | 0x6153 | `bg_color` = #D0D0D0 |
| 88 | dragger | disable | scroll_bar | 0x6168 | `bg_color` = #C0C0C066 |
| 89 | dragger | over | scroll_bar | 0x617d | `bg_color` = #C0C0C0 |
| 90 | dragger | pressed | scroll_bar | 0x6192 | `bg_color` = #C0C0C0 |
| 91 | dragger | normal | default | 0x61a7 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 92 | edit | disable | default | 0x6243 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F766<br>`border_color` = #C2C2C266<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #44444466 |
| 93 | edit | empty | default | 0x62df | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 94 | edit | empty_focus | default | 0x637b | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #338FFF<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 95 | edit | empty_over | default | 0x6417 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 96 | edit | error | default | 0x64b3 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #FF0000<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 97 | edit | focused | default | 0x654f | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #338FFF<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 98 | edit | has_value | default | 0x65eb | `has_value` = 1 (0x00000001) |
| 99 | gif | has_value | default | 0x6601 | `has_value` = 1 (0x00000001) |
| 100 | group_box | normal | default | 0x6617 | `text_color` = #444444 |
| 101 | hscroll_label | disable | default | 0x662e | `text_color` = #44444466 |
| 102 | hscroll_label | normal | default | 0x6645 | `text_color` = #444444 |
| 103 | image | normal | default | 0x665c | `bg_color` = #E1E1E1<br>`border_color` = #C2C2C2 |
| 104 | keyboard | normal | default | 0x6686 | `text_color` = #444444 |
| 105 | label | disable | default | 0x669d | `text_color` = #44444466 |
| 106 | label | normal | default | 0x66b4 | `text_align_h` = 1 (0x00000001)<br>`bg_color` = #D0D0D0<br>`text_color` = #444444 |
| 107 | line_number | disable | default | 0x66f1 | `text_align_h` = 1 (0x00000001)<br>`bg_color` = #D0D0D066<br>`text_color` = #44444466 |
| 108 | line_number | normal | default | 0x672e | `bg_color` = #FFFFFF<br>`border_color` = #E9E9E9<br>`text_color` = #444444 |
| 109 | list_item | disable | default | 0x676b | `border_color` = #E9E9E966<br>`text_color` = #44444466 |
| 110 | list_item | over | default | 0x6797 | `bg_color` = #FFFFFF<br>`border_color` = #338FFF<br>`text_color` = #444444 |
| 111 | list_item | pressed | default | 0x67d4 | `bg_color` = #338FFF<br>`border_color` = #E9E9E9<br>`text_color` = #FFFFFF |
| 112 | list_item | normal | default | 0x6811 | `bg_color` = #F4F4F4<br>`border_color` = #C2C2C2 |
| 113 | list_view | disable | default | 0x683b | `bg_color` = #F4F4F466<br>`border_color` = #C2C2C266 |
| 114 | list_view | normal | default | 0x6865 | `bg_color` = #F4F4F4<br>`border_color` = #C2C2C2 |
| 115 | list_view_h | disable | default | 0x688f | `bg_color` = #F4F4F466<br>`border_color` = #C2C2C266 |
| 116 | list_view_h | normal | default | 0x68b9 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #FFFFFF<br>`border_color` = #A0A0A0<br>`margin_left` = 34 (0x00000022)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 117 | mledit | disable | default | 0x6955 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #BEBEBE<br>`border_color` = #A0A0A0<br>`margin_left` = 34 (0x00000022)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #44444466 |
| 118 | mledit | empty | default | 0x69f1 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #FFFFFF<br>`border_color` = #A0A0A0<br>`margin_left` = 34 (0x00000022)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 119 | mledit | empty_focus | default | 0x6a8d | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #FFFFFF<br>`border_color` = #A0A0A0<br>`margin_left` = 34 (0x00000022)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 120 | mledit | empty_over | default | 0x6b29 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #FFFFFF<br>`border_color` = #A0A0A0<br>`margin_left` = 34 (0x00000022)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 121 | mledit | focused | default | 0x6bc5 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #FFFFFF<br>`border_color` = #A0A0A0<br>`margin_left` = 34 (0x00000022)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 122 | mledit | normal | default | 0x6c61 | `bg_color` = #FFFFFF<br>`border_color` = #C2C2C2 |
| 123 | overlay | normal | default | 0x6c8b | `border_color` = #C2C2C2 |
| 124 | pages | normal | default | 0x6ca4 | `bg_color` = #FFFFFF<br>`border_color` = #C2C2C2 |
| 125 | popup | normal | default | 0x6cce | `bg_color` = #D8D8D8<br>`border_color` = #D8D8D8<br>`fg_color` = #338FFF<br>`round_radius` = 5 (0x00000005)<br>`text_color` = #444444 |
| 126 | progress_bar | disable | default | 0x6d31 | `bg_color` = #D8D8D866<br>`border_color` = #D8D8D866<br>`fg_color` = #338FFF66<br>`round_radius` = 5 (0x00000005)<br>`text_color` = #44444466 |
| 127 | progress_bar | normal | default | 0x6d94 | `fg_color` = #338FFF<br>`text_color` = #444444 |
| 128 | progress_circle | disable | default | 0x6dbc | `fg_color` = #338FFF66<br>`text_color` = #44444466 |
| 129 | progress_circle | normal | default | 0x6de4 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'radio_n' |
| 130 | radio_button | disable | default | 0x6e1c | `icon_at` = 1 (0x00000001)<br>`text_color` = #44444466<br>`icon` = 'radio_d' |
| 131 | radio_button | disable_of_checked | default | 0x6e54 | `icon_at` = 1 (0x00000001)<br>`text_color` = #44444466<br>`icon` = 'radio_checked_d' |
| 132 | radio_button | focused | default | 0x6e94 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'radio_f' |
| 133 | radio_button | focused_of_checked | default | 0x6ecc | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'radio_checked_f' |
| 134 | radio_button | normal_of_checked | default | 0x6f0c | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'radio_checked_n' |
| 135 | radio_button | over | default | 0x6f4c | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'radio_o' |
| 136 | radio_button | over_of_checked | default | 0x6f84 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'radio_checked_o' |
| 137 | radio_button | pressed | default | 0x6fc4 | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'radio_p' |
| 138 | radio_button | pressed_of_checked | default | 0x6ffc | `icon_at` = 1 (0x00000001)<br>`text_color` = #444444<br>`icon` = 'radio_checked_p' |
| 139 | radio_button | normal | default | 0x703c | `text_color` = #444444 |
| 140 | rich_text | normal | default | 0x7053 | `bg_color` = #F0F0F0<br>`border_color` = #BEBEBE |
| 141 | scroll_bar_d | disable | default | 0x707d | `bg_color` = #F0F0F066<br>`border_color` = #BEBEBE66 |
| 142 | scroll_bar_d | over | default | 0x70a7 | `bg_color` = #F0F0F0<br>`border_color` = #BEBEBE |
| 143 | scroll_bar_d | pressed | default | 0x70d1 | `bg_color` = #F0F0F0<br>`border_color` = #BEBEBE |
| 144 | scroll_bar_d | normal | default | 0x70fb | `fg_color` = #808080 |
| 145 | scroll_bar_m | disable | default | 0x7110 | `fg_color` = #80808066 |
| 146 | scroll_bar_m | has_value | default | 0x7125 | `has_value` = 1 (0x00000001) |
| 147 | scroll_view | normal | default | 0x713b | `fg_color` = #338FFF40<br>`selected_fg_color` = #338FFF |
| 148 | slide_indicator | disable | default | 0x716a | `fg_color` = #338FFF20<br>`selected_fg_color` = #338FFF66 |
| 149 | slide_indicator | normal | default | 0x7199 | `fg_color` = #338FFF40<br>`selected_fg_color` = #338FFF |
| 150 | slide_indicator_arc | disable | default | 0x71c8 | `fg_color` = #338FFF20<br>`selected_fg_color` = #338FFF66 |
| 151 | slide_indicator_arc | has_value | default | 0x71f7 | `has_value` = 1 (0x00000001) |
| 152 | slide_menu | has_value | default | 0x720d | `has_value` = 1 (0x00000001) |
| 153 | slide_view | normal | default | 0x7223 | `bg_color` = #D8D8D8<br>`fg_color` = #338FFF<br>`round_radius` = 5 (0x00000005)<br>`icon` = 'rounded_n' |
| 154 | slider | disable | default | 0x7271 | `bg_color` = #D8D8D866<br>`fg_color` = #338FFF66<br>`round_radius` = 5 (0x00000005)<br>`icon` = 'rounded_n' |
| 155 | slider | focused | default | 0x72bf | `bg_color` = #D8D8D8<br>`fg_color` = #338FFF<br>`round_radius` = 5 (0x00000005)<br>`icon` = 'rounded_o' |
| 156 | slider | over | default | 0x730d | `bg_color` = #D8D8D8<br>`fg_color` = #338FFF<br>`round_radius` = 5 (0x00000005)<br>`icon` = 'rounded_o' |
| 157 | slider | pressed | default | 0x735b | `bg_color` = #D8D8D8<br>`fg_color` = #338FFF<br>`round_radius` = 5 (0x00000005)<br>`icon` = 'rounded_p' |
| 158 | slider | normal | img | 0x73a9 | `bg_image` = 'slider_bg'<br>`fg_image` = 'slider_fg'<br>`icon` = 'rounded_n' |
| 159 | slider | over | img | 0x73ee | `bg_image` = 'slider_bg'<br>`fg_image` = 'slider_fg'<br>`icon` = 'rounded_o' |
| 160 | slider | pressed | img | 0x7433 | `bg_image` = 'slider_bg'<br>`fg_image` = 'slider_fg'<br>`icon` = 'rounded_p' |
| 161 | slider | normal | default | 0x7478 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 162 | spin_box | disable | default | 0x7514 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F766<br>`border_color` = #C2C2C266<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #44444466 |
| 163 | spin_box | empty | default | 0x75b0 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 164 | spin_box | empty_focus | default | 0x764c | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #338FFF<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 165 | spin_box | empty_over | default | 0x76e8 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #C2C2C2<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #959494 |
| 166 | spin_box | error | default | 0x7784 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #FF0000<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 167 | spin_box | focused | default | 0x7820 | `text_align_h` = 2 (0x00000002)<br>`bg_color` = #F7F7F7<br>`border_color` = #338FFF<br>`margin_left` = 4 (0x00000004)<br>`selected_bg_color` = #B5D7FD<br>`selected_text_color` = #010101<br>`text_color` = #444444 |
| 168 | spin_box | normal | default | 0x78bc | `text_color` = #444444 |
| 169 | svg | normal | default | 0x78d3 | `bg_color` = #828282<br>`fg_color` = #FFFFFF<br>`margin` = 2 (0x00000002)<br>`round_radius` = 11 (0x0000000B)<br>`selected_bg_color` = #338FFF |
| 170 | switch | disable | default | 0x7937 | `bg_color` = #82828266<br>`fg_color` = #FFFFFF<br>`margin` = 2 (0x00000002)<br>`round_radius` = 11 (0x0000000B)<br>`selected_bg_color` = #338FFF66 |
| 171 | switch | normal | default | 0x799b | `border` = 8 (0x00000008)<br>`bg_color` = #FFFFFF<br>`border_color` = #C2C2C2 |
| 172 | system_bar | normal | default | 0x79d4 | `border` = 4 (0x00000004)<br>`bg_color` = #FFFFFF<br>`border_color` = #C2C2C2 |
| 173 | system_bar_bottom | normal | default | 0x7a0d | `bg_color` = #F4F4F4<br>`border_color` = #C2C2C2<br>`text_color` = #444444 |
| 174 | tab_button | disable | default | 0x7a4a | `bg_color` = #F4F4F466<br>`border_color` = #C2C2C266<br>`text_color` = #44444466 |
| 175 | tab_button | disable_of_active | default | 0x7a87 | `border` = 7 (0x00000007)<br>`bg_color` = #F4F4F466<br>`border_color` = #C2C2C266<br>`text_color` = #44444466 |
| 176 | tab_button | normal_of_active | default | 0x7ad3 | `border` = 7 (0x00000007)<br>`bg_color` = #FFFFFF<br>`border_color` = #C2C2C2<br>`text_color` = #444444 |
| 177 | tab_button | over | default | 0x7b1f | `bg_color` = #FFFFFF<br>`border_color` = #C2C2C2<br>`text_color` = #1971DD |
| 178 | tab_button | over_of_active | default | 0x7b5c | `border` = 7 (0x00000007)<br>`bg_color` = #FFFFFF<br>`border_color` = #C2C2C2<br>`text_color` = #1971DD |
| 179 | tab_button | pressed | default | 0x7ba8 | `bg_color` = #CECDCD<br>`border_color` = #C2C2C2<br>`text_color` = #444444 |
| 180 | tab_button | pressed_of_active | default | 0x7be5 | `border` = 7 (0x00000007)<br>`bg_color` = #FFFFFF<br>`border_color` = #C2C2C2<br>`text_color` = #1971DD |
| 181 | tab_button | has_value | default | 0x7c31 | `has_value` = 1 (0x00000001) |
| 182 | tab_button_group | normal | scrollable | 0x7c47 | `border` = 3 (0x00000003)<br>`border_color` = #A0A0A0 |
| 183 | tab_button_group | has_value | default | 0x7c6f | `has_value` = 1 (0x00000001) |
| 184 | tab_control | normal | default | 0x7c85 | `text_align_h` = 1 (0x00000001)<br>`bg_color` = #FFFFFF<br>`border_color` = #C2C2C2<br>`fg_color` = #C2C2C2<br>`mask_color` = #404040<br>`text_color` = #444444 |
| 185 | text_selector | disable | default | 0x7cfb | `text_align_h` = 1 (0x00000001)<br>`bg_color` = #FFFFFF<br>`border_color` = #C2C2C266<br>`fg_color` = #C2C2C2<br>`mask_color` = #C0C0C0<br>`text_color` = #44444466 |
| 186 | text_selector | has_value | default | 0x7d71 | `has_value` = 1 (0x00000001) |
| 187 | view | normal | default | 0x7d87 | `bg_color` = #FFFFFF |

## 未引用记录

`@0x497c`

- `bg_color` = #F4F4F4
- `border_color` = #C2C2C2
- `round_radius` = 4 (0x00000004)
- `text_color` = #444444

## 附录 B：home_window 完整树状文本

```text
文件     : extracted/instrument/v1_09/roma/assets/default/raw/ui/home_window.bin
大小     : 61106
magic    : 0x11221212 (OK)
消耗字节 : 61106 / 61106  (完整)
根控件   : 1   控件总数: 386

<window x=0 y=0 w=0 h=0>
  name = home_window
  style:normal:bg_color = #000000
  <pages x=0 y=0 w=1280 h=480>
    name = home_pages
    value = 0
    style:normal:border_color = #00000000
    visible = true
    <view x=0 y=0 w=100 h=100>
      self_layout = default(x=0,y=0,w=100%,h=100%)
      name = driving_page
      visible = true
      <image x=0 y=0 w=1280 h=480>
        name = DrivingBg
        draw_type = default
        image = DrivingBg2
        style:normal:round_radius = 5
        visible = true
      </image>
      <image x=0 y=0 w=1280 h=55>
        name = Bg_MaskAlarm
        draw_type = default
        image = Bg_MaskAlarmBlue
        visible = false
      </image>
      <view x=0 y=90 w=1280 h=390>
        visible = true
        name = radar_DgearUp
        <image x=343 y=79 w=594 h=339>
          name = DrivingBg_OneLane
          draw_type = default
          image = DrivingBg_OneLane2
          visible = true
        </image>
        <image x=262 y=77 w=748 h=312>
          name = DrivingBg_ThreeLane
          draw_type = default
          image = DrivingBg_ThreeLane2
          visible = false
        </image>
        <image x=534 y=29 w=202 h=184>
          name = NomCarLowBeam
          draw_type = default
          image = NomCarLowBeam
          visible = false
        </image>
        <image x=531 y=25 w=215 h=196>
          name = NomCarHighBeam
          draw_type = default
          image = NomCarHighBeam
          visible = false
        </image>
        <image x=365 y=78 w=273 h=312>
          name = ADAS_LaneL
          draw_type = default
          image = ADAS_LaneSolidLineLG
          visible = false
        </image>
        <image x=637 y=78 w=277 h=312>
          name = ADAS_LaneR
          draw_type = default
          image = ADAS_LaneSolidLineRG
          visible = false
        </image>
        <view x=412 y=0 w=454 h=390>
          name = ADAS_TgtType
          visible = false
          <image x=159 y=101 w=103 h=73>
            name = ADAS_TgtTypeCar
            draw_type = default
            image = ADAS_TgtTypeCarG
            visible = false
          </image>
          <image x=135 y=68 w=127 h=120>
            name = ADAS_TgtTypeTruck
            draw_type = default
            image = ADAS_TgtTypeTruckG
            visible = false
          </image>
          <image x=138 y=88 w=124 h=79>
            name = ADAS_TgtTypeRider
            draw_type = default
            image = ADAS_TgtTypeRiderG
            visible = false
          </image>
          <image x=134 y=82 w=128 h=85>
            name = ADAS_TgtTypeWalker
            draw_type = default
            image = ADAS_TgtTypeWalkerG
            visible = false
          </image>
          <image x=154 y=96 w=108 h=68>
            name = ADAS_TgtTypeCone
            draw_type = default
            image = ADAS_TgtTypeCone
            visible = false
          </image>
          <image x=144 y=69 w=118 h=114>
            name = ADAS_TgtTypeBus
            draw_type = default
            image = ADAS_TgtTypeBusG
            visible = false
          </image>
          <image x=152 y=96 w=110 h=100>
            name = ADAS_TgtTypeUnk
            draw_type = default
            image = ADAS_TgtTypeUnkG
            visible = false
          </image>
        </view>
        <view x=412 y=0 w=454 h=390>
          name = ADAS_TimeGapSet
          visible = false
          <image x=159 y=101 w=103 h=73>
            name = ADAS_TimeGapCar
            draw_type = default
            image = ADAS_TimeGapCar
            visible = false
          </image>
          <image x=182 y=147 w=91 h=56>
            name = ADAS_TimeGap
            draw_type = default
            image = ADAS_TimeGap4
            visible = true
          </image>
        </view>
        <image x=414 y=236 w=451 h=99>
          name = ADAS_RCWbg
          draw_type = default
          image = ADAS_RCWbg
          visible = false
        </image>
        <image x=372 y=84 w=418 h=306>
          name = ADAS_OneLaneDTLCStsL
          draw_type = default
          image = ADAS_OneLaneDTLCStsL
          visible = false
        </image>
        <image x=489 y=84 w=418 h=306>
          name = ADAS_OneLaneDTLCStsR
          draw_type = default
          image = ADAS_OneLaneDTLCStsR
          visible = false
          enable = true
        </image>
        <image x=259 y=90 w=392 h=300>
          name = ADAS_ThreeLaneDTLCStsL
          draw_type = default
          image = ADAS_ThreeLaneDTLCStsL
          visible = false
        </image>
        <image x=629 y=90 w=392 h=300>
          name = ADAS_ThreeLaneDTLCStsR
          draw_type = default
          image = ADAS_ThreeLaneDTLCStsR
          visible = false
        </image>
      </view>
      <image x=0 y=424 w=1280 h=56>
        name = DrivingBgAdorn_B
        draw_type = default
        image = DrivingBgAdorn_B2
        visible = true
      </image>
      <view x=0 y=90 w=1280 h=390>
        name = radar_DgearDown
        visible = true
        <view x=412 y=0 w=454 h=390>
          name = radar_DUnityUp
          visible = true
          <image x=134 y=183 w=55 h=28>
            name = radar_D9
            draw_type = default
            image = radar_DG9
            visible = false
          </image>
          <image x=161 y=175 w=56 h=29>
            name = radar_D1
            draw_type = default
            image = radar_DG1
            visible = false
          </image>
          <image x=199 y=175 w=27 h=28>
            name = radar_D2
            draw_type = default
            image = radar_DG2
            visible = false
          </image>
          <image x=228 y=175 w=27 h=28>
            name = radar_D3
            draw_type = default
            image = radar_DG3
            visible = false
          </image>
          <image x=235 y=175 w=60 h=29>
            name = radar_D4
            draw_type = default
            image = radar_DG4
            visible = false
          </image>
          <image x=265 y=182 w=58 h=29>
            name = radar_D10
            draw_type = default
            image = radar_DG10
            visible = false
          </image>
          <image x=128 y=139 w=200 h=35>
            name = radar_DFtestBg
            draw_type = default
            image = radar_DFtestBg
            visible = false
            <label x=60 y=0 w=38 h=35>
              name = radar_DFtest
              style:normal:text_color = #FFFFFF
              style:normal:font_name = Poppins_Regular
              visible = true
              style:normal:font_size = 30
              style:normal:text_align_h = right
              text = 0
            </label>
            <label x=102 y=0 w=28 h=35>
              name = radar_DFtestUnit
              style:normal:text_color = #FFFFFF
              style:normal:font_name = Poppins_Regular
              visible = true
              style:normal:font_size = 26
              opacity = 191
              text = cm
            </label>
          </image>
          <image x=100 y=283 w=93 h=52>
            name = radar_D11
            draw_type = default
            image = radar_DG11
            visible = false
          </image>
          <image x=105 y=295 w=107 h=70>
            name = radar_D5
            draw_type = default
            image = radar_DG5
            visible = false
          </image>
          <image x=159 y=297 w=68 h=68>
            name = radar_D6
            draw_type = default
            image = radar_DG6
            visible = false
          </image>
          <image x=230 y=297 w=68 h=68>
            name = radar_D7
            draw_type = default
            image = radar_DG7
            visible = false
          </image>
          <image x=245 y=294 w=107 h=71>
            name = radar_D8
            draw_type = default
            image = radar_DG8
            visible = false
          </image>
          <image x=264 y=283 w=93 h=52>
            name = radar_D12
            draw_type = default
            image = radar_DG12
            visible = false
          </image>
        </view>
        <image x=548 y=195 w=186 h=139>
          name = NomCar
          draw_type = default
          image = NomCar
        </image>
        <image x=546 y=193 w=56 h=64>
          name = NomCarDoorLeftF
          draw_type = default
          image = NomCarDoorLeftFC
          visible = true
          enable = true
        </image>
        <image x=537 y=202 w=63 h=70>
          name = NomCarDoorLeftR
          draw_type = default
          image = NomCarDoorLeftRC
          visible = true
        </image>
        <image x=676 y=193 w=56 h=64>
          name = NomCarDoorRightF
          draw_type = default
          image = NomCarDoorRightFC
          visible = true
        </image>
        <image x=677 y=202 w=67 h=70>
          name = NomCarDoorRightR
          draw_type = default
          image = NomCarDoorRightRC
          visible = true
        </image>
        <image x=594 y=192 w=93 h=92>
          name = NomCarDoorTail
          draw_type = default
          image = NomCarDoorTailC
          visible = true
        </image>
        <image x=616 y=284 w=45 h=29>
          name = NomCarReversingLight
          draw_type = default
          image = NomCarReversingLight
          visible = false
          enable = true
        </image>
        <image x=625 y=292 w=29 h=15>
          name = NomCarRearFog
          draw_type = default
          image = NomCarRearFog
          visible = false
          enable = true
        </image>
        <image x=599 y=251 w=84 h=12>
          name = NomCarBrakeB_RC
          draw_type = default
          image = NomCarBrakeB_RC
          visible = false
          floating = false
        </image>
        <image x=603 y=194 w=74 h=8>
          name = NomCarBrakeB_RO
          draw_type = default
          image = NomCarBrakeB_RO
          visible = false
          floating = false
        </image>
        <image x=614 y=222 w=53 h=13>
          name = NomCarBrakeH
          draw_type = default
          image = NomCarBrakeH
          visible = false
          floating = false
        </image>
        <image x=581 y=244 w=121 h=25>
          name = NomCarPosition_RC
          draw_type = default
          image = NomCarPosition_RC
          visible = false
        </image>
        <image x=581 y=194 w=121 h=76>
          name = NomCarPosition_RO
          draw_type = default
          image = NomCarPosition_RO
          visible = false
        </image>
        <image x=576 y=195 w=38 h=73>
          name = NomCarTurnLeft_DC
          draw_type = default
          image = NomCarTurnLeft_DC
          visible = false
          enable = true
        </image>
        <image x=576 y=195 w=38 h=73>
          name = NomCarTurnLeft_DO
          draw_type = default
          image = NomCarTurnLeft_DO
          visible = false
        </image>
        <image x=665 y=196 w=41 h=71>
          name = NomCarTurnRight_PC
          draw_type = default
          image = NomCarTurnRight_PC
          visible = false
        </image>
        <image x=665 y=196 w=41 h=71>
          name = NomCarTurnRight_PO
          draw_type = default
          image = NomCarTurnRight_PO
          visible = false
        </image>
        <view x=412 y=0 w=454 h=390>
          name = radar_DUnityDown
          visible = false
          <image x=122 y=263 w=214 h=36>
            name = radar_DRtestBg
            draw_type = default
            image = radar_DRtestBg
            visible = false
            <label x=66 y=0 w=38 h=36>
              name = radar_DRtest
              style:normal:text_color = #FFFFFF
              style:normal:font_name = Poppins_Regular
              visible = true
              style:normal:font_size = 30
              style:normal:text_align_h = right
              text = 0
            </label>
            <label x=108 y=0 w=29 h=36>
              name = radar_DRtestUnit
              style:normal:text_color = #FFFFFF
              style:normal:font_name = Poppins_Regular
              visible = true
              style:normal:font_size = 26
              opacity = 191
              text = cm
            </label>
          </image>
        </view>
        <image x=551 y=176 w=178 h=154>
          name = ADAS_CtrlVeh
          draw_type = default
          image = ADAS_CtrlVehR2
          visible = false
        </image>
        <image x=536 y=34 w=26 h=50>
          name = ADAS_DrvDir
          draw_type = default
          image = ADAS_DrvDirL2
          visible = false
        </image>
        <label x=592 y=29 w=121 h=40>
          name = ADAS_DrvDir_dis
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Medium
          style:normal:font_size = 40
          style:normal:text_align_h = left
          visible = false
          text = 0m
        </label>
        <label x=592 y=62 w=200 h=28>
          name = ADAS_DrvDir_name
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Regular
          style:normal:font_size = 28
          style:normal:text_align_h = left
          opacity = 166
          visible = false
          text = BeiQue Road
        </label>
      </view>
      <view x=412 y=90 w=454 h=390>
        name = radar_Rgear
        visible = false
        <image x=146 y=55 w=56 h=54>
          name = radar_R9
          draw_type = default
          image = radar_RG9
          visible = false
        </image>
        <image x=156 y=36 w=60 h=60>
          name = radar_R1
          draw_type = default
          image = radar_RG1
          visible = false
        </image>
        <image x=194 y=36 w=33 h=56>
          name = radar_R2
          draw_type = default
          image = radar_RG2
          visible = false
        </image>
        <image x=229 y=36 w=34 h=56>
          name = radar_R3
          draw_type = default
          image = radar_RG3
          visible = false
        </image>
        <image x=240 y=36 w=59 h=60>
          name = radar_R4
          draw_type = default
          image = radar_RG4
          visible = false
        </image>
        <image x=254 y=55 w=56 h=54>
          name = radar_R10
          draw_type = default
          image = radar_RG10
          visible = false
        </image>
        <label x=189 y=9 w=38 h=28>
          name = radar_RFtest
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Regular
          visible = false
          style:normal:font_size = 28
          style:normal:text_align_h = right
          text = 0
        </label>
        <label x=225 y=10 w=38 h=26>
          name = radar_RFtestUnit
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Regular
          visible = false
          style:normal:font_size = 26
          opacity = 191
          text = cm
        </label>
        <image x=146 y=224 w=56 h=54>
          name = radar_R11
          draw_type = default
          image = radar_RG11
          visible = false
        </image>
        <image x=156 y=237 w=60 h=60>
          name = radar_R5
          draw_type = default
          image = radar_RG5
          visible = false
        </image>
        <image x=194 y=241 w=33 h=56>
          name = radar_R6
          draw_type = default
          image = radar_RG6
          visible = false
        </image>
        <image x=229 y=241 w=34 h=56>
          name = radar_R7
          draw_type = default
          image = radar_RG7
          visible = false
        </image>
        <image x=240 y=237 w=59 h=60>
          name = radar_R8
          draw_type = default
          image = radar_RG8
          visible = false
        </image>
        <image x=252 y=224 w=58 h=54>
          name = radar_R12
          draw_type = default
          image = radar_RG12
          visible = false
        </image>
        <label x=189 y=299 w=38 h=28>
          name = radar_RRtest
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Regular
          visible = false
          style:normal:font_size = 28
          style:normal:text_align_h = right
          text = 0
        </label>
        <label x=225 y=300 w=38 h=26>
          name = radar_RRtestUnit
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Regular
          visible = false
          style:normal:font_size = 26
          opacity = 191
          text = cm
        </label>
        <image x=159 y=57 w=134 h=197>
          name = radar_Rcar
          draw_type = default
          image = radar_RcarEV
          visible = true
        </image>
      </view>
      <view x=0 y=0 w=640 h=480>
        name = subpages_view
        visible = true
        <image x=63 y=97 w=302 h=300>
          name = subpagesBg
          draw_type = default
          image = subpagesBg2
          visible = true
        </image>
        <pages x=0 y=0 w=640 h=480>
          name = sub_pages
          value = 0
          style:normal:border_color = #00000000
          <view x=63 y=97 w=302 h=300>
            name = subpage1_EV
            visible = true
            <image x=146 y=51 w=126 h=3>
              name = EV_subpages1_BgTrims
              draw_type = default
              image = subpagesBgTrims2
              visible = true
            </image>
            <image x=133 y=256 w=35 h=6>
              name = EV_subpages1_ICON
              draw_type = default
              image = SubpageNum2_1_2
              visible = true
            </image>
            <label x=33 y=37 w=92 h=32>
              name = EV_subpage1_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 224
              text = 行驶信息
            </label>
            <label x=32 y=97 w=84 h=29>
              name = EV_AvgBatConsp_Text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 29
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = 平均电耗
            </label>
            <label x=116 y=98 w=60 h=32>
              name = EV_AvgBatConsp_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0.0
            </label>
            <label x=178 y=105 w=102 h=23>
              name = EV_AvgBatConsp_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              sensitive = false
              style:normal:text_align_v = middle
              text = kW·h/100km
            </label>
            <label x=32 y=132 w=84 h=29>
              name = EV_Trip_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 29
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = 小计
            </label>
            <label x=75 y=133 w=101 h=32>
              name = EV_Trip_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0.0
            </label>
            <label x=249 y=140 w=25 h=23>
              name = EV_Trip_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              sensitive = false
              text = km
            </label>
            <label x=32 y=167 w=84 h=29>
              name = EV_ODO_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 29
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = 总计
            </label>
            <label x=75 y=168 w=101 h=32>
              name = EV_ODO_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <label x=249 y=175 w=25 h=23>
              name = EV_ODO_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              text = km
            </label>
          </view>
          <view x=63 y=97 w=302 h=300>
            name = subpage2or3_tire
            visible = false
            <image x=133 y=256 w=35 h=6>
              name = Tire_subpages2or3_ICON
              draw_type = default
              image = SubpageNum2_2_2
              visible = true
            </image>
            <image x=87 y=10 w=122 h=236>
              name = TirePressure_Car
              draw_type = default
              image = TirePressure_Car2
              visible = true
            </image>
            <image x=108 y=48 w=16 h=33>
              name = TirePressure_LF
              draw_type = default
              image = TirePressure_blackLF2
              visible = true
            </image>
            <label x=46 y=48 w=49 h=34>
              name = TirePressure_LFdata
              style:normal:text_color = #000000
              style:normal:font_size = 34
              opacity = 255
              style:normal:text_align_h = center
              style:normal:font_name = Poppins_Regular
              visible = true
              text = 0
            </label>
            <label x=55 y=81 w=31 h=23>
              name = TirePressure_LFunit
              style:normal:text_color = #000000
              style:normal:font_size = 23
              opacity = 166
              visible = true
              style:normal:font_name = Poppins_Light
              style:normal:text_align_h = center
              text = kPa
            </label>
            <label x=25 y=12 w=49 h=34>
              name = TireTemp_LFdata
              style:normal:text_color = #000000
              style:normal:font_size = 34
              opacity = 255
              style:normal:text_align_h = right
              visible = false
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <image x=77 y=23 w=19 h=16>
              name = TireTemp_LFunit
              draw_type = default
              image = TempUnit2
              visible = false
              opacity = 166
            </image>
            <image x=108 y=162 w=16 h=33>
              name = TirePressure_LR
              draw_type = default
              image = TirePressure_blackLR2
              visible = true
            </image>
            <label x=46 y=160 w=49 h=34>
              name = TirePressure_LRdata
              style:normal:text_color = #000000
              style:normal:font_size = 34
              opacity = 255
              style:normal:text_align_h = center
              visible = true
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <label x=55 y=191 w=31 h=23>
              name = TirePressure_LRunit
              style:normal:text_color = #000000
              style:normal:font_size = 23
              opacity = 166
              visible = true
              style:normal:font_name = Poppins_Light
              style:normal:text_align_h = center
              text = kPa
            </label>
            <label x=25 y=223 w=49 h=34>
              name = TireTemp_LRdata
              style:normal:text_color = #000000
              style:normal:font_size = 34
              opacity = 255
              style:normal:text_align_h = right
              visible = false
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <image x=77 y=233 w=19 h=16>
              name = TireTemp_LRunit
              draw_type = default
              image = TempUnit2
              visible = false
              opacity = 166
            </image>
            <image x=178 y=48 w=16 h=33>
              name = TirePressure_RF
              draw_type = default
              image = TirePressure_blackRF2
              visible = true
            </image>
            <label x=207 y=48 w=48 h=34>
              name = TirePressure_RFdata
              style:normal:text_color = #000000
              style:normal:font_size = 34
              opacity = 255
              style:normal:text_align_h = center
              style:normal:font_name = Poppins_Regular
              visible = true
              text = 0
            </label>
            <label x=215 y=81 w=31 h=23>
              name = TirePressure_RFunit
              style:normal:text_color = #000000
              style:normal:font_size = 23
              opacity = 166
              style:normal:text_align_h = center
              style:normal:font_name = Poppins_Light
              visible = true
              text = kPa
            </label>
            <label x=180 y=12 w=45 h=34>
              name = TireTemp_RFdata
              style:normal:text_color = #000000
              style:normal:font_size = 34
              opacity = 255
              style:normal:text_align_h = right
              visible = false
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <image x=225 y=23 w=19 h=16>
              name = TireTemp_RFunit
              draw_type = default
              image = TempUnit2
              visible = false
              opacity = 166
            </image>
            <image x=178 y=162 w=16 h=33>
              name = TirePressure_RR
              draw_type = default
              image = TirePressure_blackRR2
              visible = true
            </image>
            <label x=207 y=160 w=48 h=34>
              name = TirePressure_RRdata
              style:normal:text_color = #000000
              style:normal:font_size = 34
              opacity = 255
              style:normal:text_align_h = center
              visible = true
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <label x=215 y=191 w=31 h=23>
              name = TirePressure_RRunit
              style:normal:text_color = #000000
              style:normal:font_size = 23
              opacity = 166
              style:normal:text_align_h = center
              visible = true
              style:normal:font_name = Poppins_Light
              text = kPa
            </label>
            <label x=180 y=223 w=45 h=34>
              name = TireTemp_RRdata
              style:normal:text_color = #000000
              style:normal:font_size = 34
              opacity = 255
              style:normal:text_align_h = right
              visible = false
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <image x=225 y=233 w=19 h=16>
              name = TireTemp_RRunit
              draw_type = default
              image = TempUnit2
              visible = false
              opacity = 166
            </image>
          </view>
          <view x=63 y=97 w=302 h=300>
            name = subpage1_PHEV
            visible = false
            <image x=146 y=51 w=126 h=3>
              name = PHEV_subpages1_BgTrims
              draw_type = default
              image = subpagesBgTrims2
              visible = true
            </image>
            <image x=133 y=256 w=35 h=6>
              name = PHEV_subpages1_ICON
              draw_type = default
              image = SubpageNum4_1_2
              visible = true
            </image>
            <label x=33 y=37 w=92 h=32>
              name = PHEV_subpage1_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 224
              text = 行驶里程
            </label>
            <label x=32 y=86 w=84 h=29>
              name = PHEV_Trip_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 29
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = 小计
            </label>
            <label x=80 y=87 w=161 h=32>
              name = PHEV_Trip_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0.0
            </label>
            <label x=248 y=94 w=25 h=23>
              name = PHEV_Trip_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              sensitive = false
              text = km
            </label>
            <label x=32 y=121 w=84 h=29>
              name = PHEV_ODO_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 29
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = 总计
            </label>
            <label x=80 y=122 w=161 h=32>
              name = PHEV_ODO_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <label x=248 y=129 w=25 h=23>
              name = PHEV_ODO_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              text = km
            </label>
            <label x=32 y=159 w=84 h=30>
              name = PHEV_HEVODO_Text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 30
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = HEV
            </label>
            <label x=80 y=160 w=161 h=32>
              name = PHEV_HEVODO_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <label x=248 y=167 w=25 h=23>
              name = PHEV_HEVODO_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              sensitive = false
              text = km
            </label>
            <label x=32 y=193 w=84 h=30>
              name = PHEV_EVODO_Text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 30
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = EV
            </label>
            <label x=80 y=194 w=161 h=32>
              name = PHEV_EVODO_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0
            </label>
            <label x=248 y=201 w=25 h=23>
              name = PHEV_EVODO_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              sensitive = false
              text = km
            </label>
          </view>
          <view x=63 y=97 w=302 h=300>
            name = subpage2_PHEV
            visible = true
            <image x=146 y=51 w=126 h=3>
              name = PHEV_subpages2_BgTrims
              draw_type = default
              image = subpagesBgTrims2
              visible = true
            </image>
            <image x=133 y=256 w=35 h=6>
              name = PHEV_subpages2_ICON
              draw_type = default
              image = SubpageNum4_2_2
              visible = true
            </image>
            <label x=33 y=37 w=97 h=32>
              name = PHEV_subpage2_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 224
              text = 近50公里
            </label>
            <label x=32 y=97 w=84 h=29>
              name = PHEV_AvgBatConsp_Text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 29
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = 平均电耗
            </label>
            <label x=116 y=98 w=60 h=32>
              name = PHEV_AvgBatConsp_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0.0
            </label>
            <label x=178 y=105 w=102 h=23>
              name = PHEV_AvgBatConsp_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              sensitive = false
              text = kW·h/100km
            </label>
            <label x=32 y=132 w=84 h=29>
              name = PHEV_AvgFuelConsp_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 29
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = 平均油耗
            </label>
            <label x=116 y=133 w=60 h=32>
              name = PHEV_AvgFuelConsp_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0.0
            </label>
            <label x=209 y=140 w=64 h=23>
              name = PHEV_AvgFuelConsp_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              sensitive = false
              text = L/100km
            </label>
            <label x=32 y=167 w=84 h=29>
              name = PHEV_AvgEngConsp_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 29
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 166
              text = 综合能耗
            </label>
            <label x=116 y=168 w=60 h=32>
              name = PHEV_AvgEngConsp_data
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = right
              style:normal:font_name = Poppins_Regular
              text = 0.0
            </label>
            <label x=209 y=175 w=64 h=23>
              name = PHEV_AvgEngConsp_unit
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 23
              style:normal:text_align_h = left
              opacity = 166
              style:normal:font_name = Poppins_Regular
              text = L/100km
            </label>
          </view>
          <view x=63 y=97 w=302 h=300>
            name = subpage4_PHEV
            visible = true
            <image x=146 y=51 w=126 h=3>
              name = PHEV_subpages4_BgTrims
              draw_type = default
              image = subpagesBgTrims2
              visible = true
            </image>
            <image x=133 y=256 w=35 h=6>
              name = PHEV_subpages4_ICON
              draw_type = default
              image = SubpageNum4_4_2
              visible = true
            </image>
            <label x=33 y=37 w=95 h=32>
              name = PHEV_subpage4_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 224
              text = 能量流
            </label>
            <image x=15 y=76 w=299 h=179>
              name = EngyFlwCarMod
              draw_type = default
              image = EngyFlwCarMod2
              visible = true
            </image>
            <image_animation x=49 y=125 w=29 h=44>
              name = EngyFlwAni1
              image = EngyFlwAni1_
              start_index = 1
              end_index = 22
              format = %s%d
              interval = 33
              enable = true
              auto_play = false
              visible = false
            </image_animation>
            <image_animation x=49 y=125 w=87 h=44>
              name = EngyFlwAni2
              image = EngyFlwAni2_
              start_index = 1
              end_index = 22
              format = %s%d
              interval = 33
              reverse = false
              auto_play = false
              visible = false
            </image_animation>
            <image_animation x=61 y=125 w=75 h=44>
              name = EngyFlwAni3
              image = EngyFlwAni3_
              start_index = 1
              end_index = 22
              format = %s%d
              interval = 33
              auto_play = false
              visible = false
            </image_animation>
            <image_animation x=49 y=125 w=87 h=44>
              name = EngyFlwAni5
              image = EngyFlwAni5_
              start_index = 1
              end_index = 22
              format = %s%d
              interval = 33
              auto_play = false
              visible = false
            </image_animation>
            <image_animation x=49 y=149 w=87 h=9>
              name = EngyFlwAni6
              image = EngyFlwAni6_
              start_index = 1
              end_index = 22
              format = %s%d
              interval = 33
              auto_play = false
              visible = false
            </image_animation>
            <image_animation x=61 y=125 w=75 h=44>
              name = EngyFlwAni12
              image = EngyFlwAni12_
              start_index = 1
              end_index = 22
              format = %s%d
              interval = 33
              auto_play = false
              visible = false
            </image_animation>
            <image x=22 y=134 w=30 h=30>
              name = EngyFlwEngine
              draw_type = default
              image = EngyFlwEngine_NotWork
              visible = true
            </image>
            <image x=127 y=133 w=71 h=36>
              name = EngyFlwBatBar
              draw_type = default
              image = EngyFlwBatBar_G0
              visible = true
            </image>
            <image x=15 y=76 w=299 h=179>
              name = EngyFlwCarModTyre
              draw_type = default
              image = EngyFlwCarModTyre
              visible = true
            </image>
            <label x=137 y=133 w=36 h=30>
              name = EngyFlwBatSoc_dat
              style:normal:font_size = 30
              style:normal:text_color = #0D1316
              style:normal:font_name = Poppins_Regular
              style:normal:text_align_h = center
              visible = true
              text = 0
            </label>
            <label x=166 y=136 w=14 h=26>
              name = EngyFlwBatSoc_unit
              opacity = 191
              style:normal:text_color = #0D1316
              style:normal:font_size = 26
              style:normal:font_name = Poppins_Regular
              style:normal:text_align_h = left
              visible = true
              text = %
            </label>
            <image x=60 y=143 w=19 h=14>
              name = EngyFlwCoupler
              draw_type = default
              image = EngyFlwCoupler
              visible = false
            </image>
          </view>
          <view x=63 y=97 w=302 h=300>
            name = subpage_Chrg
            visible = true
            <image x=146 y=51 w=126 h=3>
              name = Chrg_subpages_BgTrims
              draw_type = default
              image = subpagesBgTrims2
              visible = true
            </image>
            <label x=33 y=37 w=95 h=32>
              name = Chrg_subpage_text
              visible = true
              style:normal:text_color = #000000
              style:normal:font_size = 32
              style:normal:text_align_h = left
              style:normal:font_name = default
              opacity = 224
              text = 充电信息
            </label>
            <label x=32 y=97 w=133 h=29>
              name = ChrgRemainTim_text
              style:normal:font_size = 29
              style:normal:font_name = default
              style:normal:text_color = #000000
              style:normal:text_align_h = left
              opacity = 166
              visible = true
              text = 预计充满时间
            </label>
            <label x=32 y=126 w=44 h=34>
              name = ChrgRemainTimHour_dat
              style:normal:font_size = 34
              style:normal:font_name = Poppins_Regular
              style:normal:text_color = #000000
              style:normal:text_align_h = left
              opacity = 255
              visible = true
              text = 0
            </label>
            <label x=51 y=131 w=36 h=25>
              name = ChrgRemainTimHour_unit
              style:normal:font_size = 25
              style:normal:font_name = default
              style:normal:text_color = #000000
              style:normal:text_align_h = left
              opacity = 166
              visible = true
              text = 小时
            </label>
            <label x=92 y=126 w=29 h=34>
              name = ChrgRemainTimMinute_dat
              style:normal:font_size = 34
              style:normal:font_name = Poppins_Regular
              style:normal:text_color = #000000
              style:normal:text_align_h = left
              opacity = 255
              visible = true
              text = 00
            </label>
            <label x=125 y=131 w=36 h=25>
              name = ChrgRemainTimMinute_unit
              style:normal:font_size = 25
              style:normal:font_name = default
              style:normal:text_color = #000000
              style:normal:text_align_h = left
              opacity = 166
              visible = true
              text = 分钟
            </label>
            <label x=32 y=167 w=88 h=29>
              name = ChrgPower_text
              style:normal:font_size = 29
              style:normal:font_name = default
              style:normal:text_color = #000000
              style:normal:text_align_h = left
              opacity = 166
              visible = true
              text = 充电功率
            </label>
            <label x=32 y=196 w=81 h=34>
              name = ChrgPower_dat
              style:normal:font_size = 34
              style:normal:font_name = Poppins_Regular
              style:normal:text_color = #000000
              style:normal:text_align_h = left
              opacity = 255
              visible = true
              text = 0.0
            </label>
            <label x=75 y=203 w=25 h=24>
              name = ChrgPower_unit
              style:normal:font_size = 24
              style:normal:font_name = Poppins_Regular
              style:normal:text_color = #000000
              style:normal:text_align_h = left
              opacity = 166
              visible = true
              text = kW
            </label>
          </view>
          <view x=0 y=0 w=640 h=480>
            name = retain_subpage
            visible = true
          </view>
        </pages>
      </view>
      <view x=0 y=0 w=1280 h=480>
        name = Misc_view
        visible = true
        <image x=1141 y=282 w=38 h=38>
          name = MainGear
          draw_type = default
          image = Gear_P2
          visible = false
        </image>
        <label x=882 y=96 w=237 h=191>
          name = Speed_dat
          visible = true
          style:normal:text_color = #0D1316
          style:normal:font_size = 174
          style:normal:font_name = Poppins_Regular
          style:normal:text_align_h = right
          text = 0
        </label>
        <label x=1121 y=205 w=53 h=32>
          name = Speed_unit
          visible = true
          style:normal:text_color = #0D1317
          style:normal:font_size = 28
          style:normal:font_name = Poppins_Light
          opacity = 191
          style:normal:text_align_h = left
          text = km/h
        </label>
        <image x=930 y=258 w=256 h=22>
          name = PWRbarBg
          draw_type = default
          image = PWRbarBg
          visible = true
        </image>
        <progress_bar x=1018 y=266 w=161 h=4>
          name = PWRbarP
          style:normal:border_color = #00000000
          style:normal:text_color = #00000000
          style:normal:bg_color = #00000000
          style:normal:fg_color = #00000000
          style:normal:fg_image = PWRbarP
          visible = false
          value = 0
        </progress_bar>
        <progress_bar x=936 y=266 w=81 h=4>
          name = PWRbarN
          style:normal:border_color = #00000000
          style:normal:text_color = #00000000
          style:normal:bg_color = #00000000
          style:normal:fg_color = #00000000
          style:normal:fg_image = PWRbarN
          reverse = true
          visible = false
          value = 0
        </progress_bar>
        <label x=935 y=273 w=95 h=50>
          name = PWRpct_Dat
          visible = false
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Regular
          style:normal:font_size = 50
          style:normal:text_align_h = left
          text = 0
        </label>
        <label x=963 y=292 w=71 h=24>
          name = PWRpct_Unit
          visible = false
          style:normal:font_name = Poppins_Light
          style:normal:font_size = 24
          style:normal:text_align_h = left
          opacity = 191
          style:normal:text_color = #0D1316
          text = %POWER
        </label>
        <label x=935 y=273 w=95 h=50>
          name = PWRvalue_Dat
          visible = true
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Regular
          style:normal:font_size = 50
          style:normal:text_align_h = left
          text = 0
        </label>
        <label x=963 y=292 w=26 h=24>
          name = PWRvalue_Unit
          visible = true
          style:normal:font_name = Poppins_Light
          style:normal:font_size = 24
          style:normal:text_align_h = left
          opacity = 191
          style:normal:text_color = #0D1316
          text = kW
        </label>
        <label x=157 y=18 w=59 h=32>
          name = time_info
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Regular
          style:normal:font_size = 32
          style:normal:text_align_h = center
          visible = false
          text = 0:00
        </label>
        <label x=1046 y=18 w=58 h=32>
          name = temp_Dat
          style:normal:text_color = #0D1316
          style:normal:font_name = Poppins_Regular
          style:normal:font_size = 32
          style:normal:text_align_h = right
          visible = false
          text = 0
        </label>
        <image x=1106 y=27 w=16 h=15>
          name = temp_Unit
          draw_type = default
          image = TempUnit2
          visible = false
        </image>
        <image x=21 y=447 w=31 h=21>
          name = BatterySoc_ICON
          draw_type = default
          image = BatterySoc_ICONy
        </image>
        <progress_bar x=59 y=458 w=70 h=10>
          name = BatSoc_bar
          style:normal:border_color = #00000000
          style:normal:text_color = #00000000
          style:normal:bg_color = #00000000
          style:normal:bg_image = BatterySoc_bg
          style:normal:fg_color = #00000000
          style:normal:fg_image = BatterySoc_G
          style:normal:round_radius = 5
          style:normal:bg_image_draw_type = default
          style:normal:fg_image_draw_type = default
          value = 0
        </progress_bar>
        <image x=929 y=446 w=73 h=17>
          name = ICON_READY
          draw_type = default
          image = ICON_READY
          visible = false
          style:normal:text_color = #00000000
          style:normal:round_radius = 20
        </image>
        <image x=1122 y=441 w=31 h=26>
          name = DriveModeICON
          draw_type = default
          image = DriveModeICON_ECOadd
          visible = false
        </image>
        <label x=1158 y=443 w=112 h=29>
          name = DriveModeText
          visible = false
          style:normal:text_color = #0D1316
          style:normal:font_name = default
          style:normal:font_size = 29
          style:normal:text_align_h = left
          text = 经济模式+
        </label>
        <view x=0 y=424 w=1280 h=56>
          name = DriveModeView_EV
          visible = false
          <label x=62 y=5 w=41 h=30>
            name = BatSoc_dat_EV
            style:normal:font_size = 30
            style:normal:text_color = #0D1316
            style:normal:font_name = Poppins_Regular
            style:normal:text_align_h = right
            text = 0
          </label>
          <label x=105 y=8 w=14 h=26>
            name = BatSoc_unit_EV
            opacity = 191
            style:normal:text_color = #0D1316
            style:normal:font_size = 26
            style:normal:font_name = Poppins_Regular
            style:normal:text_align_h = left
            text = %
          </label>
          <label x=136 y=15 w=70 h=32>
            name = BatRange_dat_EV
            style:normal:font_size = 32
            style:normal:text_color = #0D1316
            style:normal:font_name = Poppins_Regular
            visible = true
            style:normal:text_align_h = right
            text = 0
          </label>
          <label x=209 y=20 w=30 h=26>
            name = BatRange_unit_EV
            opacity = 153
            style:normal:text_color = #0D1316
            style:normal:text_align_h = left
            style:normal:font_size = 26
            style:normal:font_name = Poppins_Regular
            visible = true
            text = km
          </label>
        </view>
        <view x=0 y=424 w=1280 h=56>
          name = DriveModeView_PHEV
          visible = false
          <label x=47 y=5 w=56 h=30>
            name = BatRange_dat_PHEV
            style:normal:font_size = 30
            style:normal:text_color = #0D1316
            style:normal:font_name = Poppins_Regular
            style:normal:text_align_h = right
            visible = true
            text = 0
          </label>
          <label x=105 y=8 w=29 h=26>
            name = BatRange_unit_PHEV
            opacity = 191
            style:normal:text_color = #0D1316
            style:normal:font_size = 26
            style:normal:font_name = Poppins_Regular
            style:normal:text_align_h = left
            visible = true
            text = km
          </label>
          <image x=144 y=22 w=36 h=22>
            name = FuelOil_ICON
            draw_type = default
            image = FuelOil_ICONy2
            visible = true
          </image>
          <progress_bar x=187 y=34 w=70 h=10>
            name = FuelOil_bar
            style:normal:border_color = #00000000
            style:normal:text_color = #00000000
            style:normal:bg_color = #00000000
            style:normal:bg_image = FuelOil_bg
            style:normal:fg_color = #00000000
            style:normal:fg_image = FuelOil_B
            style:normal:bg_image_draw_type = default
            style:normal:fg_image_draw_type = default
            value = 0
          </progress_bar>
          <label x=175 y=5 w=56 h=30>
            name = FuelOilRange_dat
            style:normal:font_size = 30
            style:normal:text_color = #0D1316
            visible = true
            style:normal:font_name = Poppins_Regular
            style:normal:text_align_h = right
            text = 0
          </label>
          <label x=233 y=8 w=29 h=26>
            name = FuelOilRange_unit
            opacity = 191
            style:normal:text_color = #0D1316
            style:normal:font_size = 26
            style:normal:font_name = Poppins_Regular
            style:normal:text_align_h = left
            text = km
          </label>
          <label x=262 y=15 w=72 h=32>
            name = TotalRange_Dat
            style:normal:font_size = 32
            style:normal:text_color = #0D1316
            style:normal:font_name = Poppins_Regular
            visible = true
            style:normal:text_align_h = right
            text = 0
          </label>
          <label x=338 y=20 w=29 h=26>
            name = TotalRange_Unit
            opacity = 153
            style:normal:text_color = #0D1316
            style:normal:text_align_h = left
            style:normal:font_size = 26
            style:normal:font_name = Poppins_Regular
            visible = true
            text = km
          </label>
          <label x=1023 y=19 w=89 h=29>
            name = ICON_EVorHEV
            style:normal:text_color = #0D1316
            style:normal:font_size = 29
            style:normal:text_align_h = center
            visible = true
            style:normal:font_name = default
            text = 纯电优先
          </label>
        </view>
      </view>
      <view x=0 y=0 w=1280 h=480>
        name = ICON_view
        visible = true
        <image x=91 y=13 w=42 h=42>
          name = ICON_EDR
          draw_type = default
          image = ICON_EDR
          visible = false
        </image>
        <image x=283 y=13 w=42 h=42>
          name = ICON_SeatBelt
          draw_type = default
          image = ICON_SeatBelt
          visible = false
        </image>
        <image x=333 y=13 w=42 h=42>
          name = ICON_SeatBelt2
          draw_type = default
          image = ICON_SeatBelt2
          visible = false
        </image>
        <image x=379 y=13 w=42 h=42>
          name = ICON_AirBag
          draw_type = default
          image = ICON_AirBag
          visible = false
        </image>
        <image x=426 y=13 w=42 h=42>
          name = ICON_DoorOpen
          draw_type = default
          image = ICON_DoorOpen
          visible = false
        </image>
        <image x=474 y=13 w=42 h=42>
          name = ICON_TrunLeft
          draw_type = default
          image = ICON_TrunLeft
          visible = false
        </image>
        <image x=521 y=13 w=42 h=42>
          name = ICON_FrontFog
          draw_type = default
          image = ICON_FrontFog
          visible = false
        </image>
        <image x=570 y=13 w=42 h=42>
          name = ICON_RearFog
          draw_type = default
          image = ICON_RearFog
          visible = false
        </image>
        <image x=618 y=13 w=42 h=42>
          name = ICON_LowBeam
          draw_type = default
          image = ICON_LowBeam
          visible = false
        </image>
        <image x=666 y=13 w=42 h=42>
          name = ICON_HighBeam
          draw_type = default
          image = ICON_HighBeam
          visible = false
        </image>
        <image x=714 y=13 w=42 h=42>
          name = ICON_SideMarker
          draw_type = default
          image = ICON_SideMarker
          visible = false
        </image>
        <image x=762 y=13 w=42 h=42>
          name = ICON_TrunRight
          draw_type = default
          image = ICON_TrunRight
          visible = false
        </image>
        <image x=810 y=13 w=42 h=42>
          name = ICON_ESCWork
          draw_type = default
          image = ICON_ESCWork
          visible = false
        </image>
        <image x=858 y=13 w=42 h=42>
          name = ICON_ESCOff
          draw_type = default
          image = ICON_ESCOff
          visible = false
        </image>
        <image x=1135 y=13 w=42 h=42>
          name = ICON_VehicleInsulatedFalut
          draw_type = default
          image = ICON_VehicleInsulatedFalut
          visible = false
        </image>
        <image x=906 y=13 w=42 h=42>
          name = ICON_VehicleFault
          draw_type = default
          image = ICON_VehicleFault
          visible = false
        </image>
        <image x=954 y=13 w=42 h=42>
          name = ICON_DrivingPowerLimit
          draw_type = default
          image = ICON_DrivingPowerLimit
          visible = false
        </image>
        <image x=1002 y=13 w=42 h=42>
          name = ICON_MotorOverHeat
          draw_type = default
          image = ICON_MotorOverHeat
          visible = false
        </image>
        <image x=91 y=57 w=42 h=42>
          name = ICON_LAMOff
          draw_type = default
          image = ICON_LAMOff
          visible = false
        </image>
        <image x=187 y=57 w=42 h=42>
          name = ICON_EVP
          draw_type = default
          image = ICON_EVP
          visible = false
        </image>
        <image x=235 y=57 w=42 h=42>
          name = ICON_ChargingLine
          draw_type = default
          image = ICON_ChargingLine
          visible = false
        </image>
        <image x=283 y=57 w=42 h=42>
          name = ICON_ChargingStatus
          draw_type = default
          image = ICON_ChargingStatus
          visible = false
        </image>
        <image x=332 y=57 w=42 h=42>
          name = ICON_BatteryHeat
          draw_type = default
          image = ICON_BatteryHeat
          visible = false
        </image>
        <image x=378 y=57 w=42 h=42>
          name = ICON_Battery12VFault
          draw_type = default
          image = ICON_Battery12VFault
          visible = false
        </image>
        <image x=426 y=57 w=42 h=42>
          name = ICON_BatteryThermalRunaway
          draw_type = default
          image = ICON_BatteryThermalRunaway
          visible = false
        </image>
        <image x=474 y=57 w=40 h=40>
          name = ICON_Antitheft
          draw_type = default
          image = ICON_Antitheft
          visible = false
        </image>
        <image x=522 y=57 w=42 h=42>
          name = ICON_HDC
          draw_type = default
          image = ICON_HDC_G
          visible = false
        </image>
        <image x=569 y=57 w=42 h=42>
          name = ICON_AVHWork
          draw_type = default
          image = ICON_AVHWork
          visible = false
        </image>
        <image x=569 y=57 w=42 h=42>
          name = ICON_AVHFault
          draw_type = default
          image = ICON_AVHFault
          visible = false
        </image>
        <image x=618 y=57 w=42 h=42>
          name = ICON_EPBWork
          draw_type = default
          image = ICON_EPBWork
          visible = false
        </image>
        <image x=666 y=57 w=42 h=42>
          name = ICON_EPBFault
          draw_type = default
          image = ICON_EPBFault
          visible = false
        </image>
        <image x=714 y=57 w=42 h=42>
          name = ICON_BrakeSystem
          draw_type = default
          image = ICON_BrakeSystem
          visible = false
        </image>
        <image x=762 y=57 w=40 h=42>
          name = ICON_ABS
          draw_type = default
          image = ICON_ABS
          visible = false
        </image>
        <image x=379 y=102 w=42 h=42>
          name = ICON_TirePressure
          draw_type = default
          image = ICON_TirePressure
          visible = false
        </image>
        <image x=427 y=102 w=42 h=42>
          name = ICON_EPSFault
          draw_type = default
          image = ICON_EPSFault
          visible = false
        </image>
        <image x=1028 y=282 w=42 h=42>
          name = ICON_PowerRecycle
          draw_type = default
          image = ICON_PowerRecycle
          visible = false
        </image>
        <image x=906 y=334 w=42 h=42>
          name = ICON_WaterOverheat
          draw_type = default
          image = ICON_WaterTemp
          visible = false
        </image>
        <image x=954 y=334 w=42 h=42>
          name = ICON_TransMlf
          draw_type = default
          image = ICON_ActuatingSystem
          visible = false
        </image>
        <image x=1002 y=334 w=42 h=42>
          name = ICON_GPF
          draw_type = default
          image = ICON_GPF
          visible = false
        </image>
        <image x=1051 y=334 w=42 h=42>
          name = ICON_EngineFault
          draw_type = default
          image = ICON_EngineFault
          visible = false
        </image>
        <image x=1098 y=334 w=42 h=42>
          name = ICON_EngOilPrs
          draw_type = default
          image = ICON_LubeOilPress
          visible = false
        </image>
        <image x=1145 y=334 w=42 h=42>
          name = ICON_HoodOpen
          draw_type = default
          image = ICON_HoodOpen
          visible = false
        </image>
        <image x=1195 y=334 w=42 h=42>
          name = ICON_TrailDoorOpen
          draw_type = default
          image = ICON_TrailDoorOpen
          visible = false
        </image>
        <image x=906 y=378 w=42 h=42>
          name = ICON_EBSFault
          draw_type = default
          image = ICON_EBSFaultRed
          visible = false
        </image>
        <image x=1053 y=387 w=27 h=26>
          name = ICON_SeatBelt3
          draw_type = default
          image = ICON_SeatBelt3
          visible = false
        </image>
        <image x=1081 y=387 w=28 h=26>
          name = ICON_SeatBelt4
          draw_type = default
          image = ICON_SeatBelt4
          visible = false
        </image>
        <image x=1110 y=387 w=28 h=26>
          name = ICON_SeatBelt5
          draw_type = default
          image = ICON_SeatBelt5
          visible = false
        </image>
        <image x=234 y=13 w=40 h=40>
          name = ADAS_Collision
          draw_type = default
          image = ADAS_Collision
          visible = false
        </image>
        <image x=139 y=57 w=42 h=42>
          name = ADAS_AutoHighLowBeamY
          draw_type = default
          image = ADAS_AutoHighLowBeamY
          visible = false
        </image>
        <image x=821 y=73 w=91 h=35>
          name = ADAS_TrafficLight
          draw_type = default
          image = ADAS_TrafficLightR
          visible = false
        </image>
        <image x=936 y=67 w=46 h=46>
          name = ADAS_RoadLimitSpeed
          draw_type = default
          image = ADAS_LimitSpeed
          style:normal:text_color = #0D1316
          style:normal:font_size = 19
          visible = false
        </image>
        <label x=936 y=68 w=46 h=46>
          name = ADAS_RoadLimitSpeedData
          style:normal:font_name = Poppins_Medium
          style:normal:font_size = 28
          visible = false
          style:normal:text_color = #0D1316
          text = 0
        </label>
        <image x=1000 y=67 w=47 h=47>
          name = ADAS_ACCSet
          draw_type = default
          image = ADAS_ACCSetB
          visible = false
        </image>
        <label x=1000 y=68 w=47 h=47>
          name = ADAS_ACCSetSpeed
          style:normal:text_color = #0D1316
          visible = false
          style:normal:font_size = 28
          style:normal:font_name = Poppins_Medium
          text = 0
        </label>
        <image x=1066 y=67 w=47 h=46>
          name = ADAS_ADASWkIndLt
          draw_type = default
          image = ADAS_ADASWkIndLtB
          visible = false
        </image>
        <image x=1131 y=67 w=46 h=46>
          name = ADAS_MemoryDriving
          draw_type = default
          image = ADAS_MemoryDrivingB
          visible = false
        </image>
        <image x=810 y=195 w=42 h=42>
          name = ADAS_LaneDepartureForewarn
          draw_type = default
          image = ADAS_LaneDepartureForewarn
          visible = false
        </image>
        <image x=810 y=138 w=42 h=42>
          name = ADAS_LaneDeparture
          draw_type = default
          image = ADAS_LaneDepartureY
          visible = false
        </image>
      </view>
      <view x=0 y=0 w=1280 h=480>
        name = Popups_view
        visible = true
        <image x=489 y=110 w=302 h=54>
          name = ADAS_Popups54
          draw_type = default
          image = ADAS_Popups54_2
          visible = false
        </image>
        <image x=489 y=110 w=302 h=79>
          name = ADAS_Popups79
          draw_type = default
          image = ADAS_Popups79_2
          visible = false
        </image>
        <image x=489 y=110 w=302 h=54>
          name = ADAS_PopupsR54
          draw_type = default
          image = ADAS_PopupsR54_2
          visible = false
        </image>
        <image x=489 y=110 w=302 h=79>
          name = ADAS_PopupsR79
          draw_type = default
          image = ADAS_PopupsR79_2
          visible = false
        </image>
        <label x=489 y=110 w=302 h=79>
          name = ADAS_PopupsText
          style:normal:text_color = #0D1316
          style:normal:font_size = 29
          style:normal:font_name = default
          visible = false
          text = 智能巡航辅助已激活
注意：辅助驾驶≠自动驾驶
        </label>
        <image x=489 y=110 w=302 h=79>
          name = ADAS_Popups_DrTakovRqst79
          draw_type = default
          image = ADAS_Popups_DrTakovRqst79_2
          visible = false
        </image>
        <image x=539 y=121 w=65 h=57>
          name = ADAS_Popups_DrTakovRqstICON
          draw_type = default
          image = ADAS_Popups_DrTakovRqstICON
          visible = false
        </image>
        <label x=620 y=110 w=171 h=79>
          name = ADAS_Popups_DrTakovRqstText
          style:normal:text_color = #0D1316
          style:normal:font_size = 29
          style:normal:font_name = default
          visible = false
          style:normal:text_align_h = left
          text = 请轻转方向盘
        </label>
        <image x=489 y=210 w=302 h=54>
          name = Motormeter_PopupsBg54
          draw_type = default
          image = Motormeter_PopupsBg54_2
          visible = false
        </image>
        <image x=489 y=210 w=302 h=79>
          name = Motormeter_PopupsBg79
          draw_type = default
          image = Motormeter_PopupsBg79_2
          visible = false
        </image>
        <label x=489 y=210 w=302 h=54>
          name = Motormeter_PopupsText
          style:normal:text_color = #0D1316
          style:normal:font_size = 29
          style:normal:font_name = default
          visible = false
          enable = true
          text = 车辆故障，请尽快离开车辆
        </label>
        <view x=484 y=428 w=312 h=48>
          name = Log_Popups
          style:normal:round_radius = 15
          style:normal:bg_color = #FAFDFF
          opacity = 255
          visible = false
          <label x=0 y=0 w=312 h=48>
            name = Log_PopupsText
            style:normal:font_size = 29
            style:normal:font_name = default
            style:normal:text_color = #0D1316
            text = 读取Log完成
          </label>
        </view>
        <view x=0 y=0 w=148 h=120>
          name = Dev_Info
          style:normal:bg_color = #FAFDFF
          style:normal:round_radius = 5
          visible = false
          <label x=6 y=3 w=137 h=19>
            name = Software_Ver
            style:normal:text_color = #0D1316
            style:normal:font_size = 19
            style:normal:font_name = default
            style:normal:text_align_h = left
            opacity = 191
            text = MCU软件版本: V1.00
          </label>
          <label x=6 y=19 w=105 h=18>
            name = Software_MfgDate
            style:normal:text_color = #0D1316
            style:normal:font_size = 18
            style:normal:font_name = default
            style:normal:text_align_h = left
            opacity = 191
            text = 2023-03-31
          </label>
          <label x=6 y=35 w=137 h=19>
            name = SocSoftware_Ver
            style:normal:text_color = #0D1316
            style:normal:font_size = 19
            style:normal:font_name = default
            style:normal:text_align_h = left
            opacity = 191
            visible = true
            text = SOC软件版本: V1.00
          </label>
          <label x=6 y=51 w=105 h=18>
            name = SocSoftware_MfgDate
            style:normal:text_color = #0D1316
            style:normal:font_size = 18
            style:normal:font_name = default
            style:normal:text_align_h = left
            opacity = 191
            visible = true
            text = 2023-03-31
          </label>
          <label x=6 y=67 w=137 h=19>
            name = Hardware_Ver
            style:normal:text_color = #0D1316
            style:normal:font_size = 19
            style:normal:font_name = default
            style:normal:text_align_h = left
            opacity = 191
            text = 硬件版本: V1.00
          </label>
          <label x=6 y=83 w=105 h=18>
            name = Hardware_MfgDate
            style:normal:text_color = #0D1316
            style:normal:font_size = 18
            style:normal:font_name = default
            style:normal:text_align_h = left
            opacity = 191
            focusable = true
            text = 2023-03-31
          </label>
          <label x=6 y=99 w=105 h=18>
            name = Vendor_Code
            style:normal:text_color = #0D1316
            style:normal:font_size = 18
            style:normal:font_name = default
            style:normal:text_align_h = left
            opacity = 191
            text = 8450555
          </label>
        </view>
      </view>
    </view>
    <view x=0 y=0 w=100 h=100>
      self_layout = default(x=0,y=0,w=100%,h=100%)
      name = igoff_page
      visible = true
      <image x=0 y=0 w=1280 h=480>
        name = IGOFFBg
        draw_type = default
        image = DrivingBg2
        visible = false
        <image x=578 y=148 w=122 h=188>
          name = LightNotOffCar
          draw_type = default
          image = LightNotOffCar_EV
          enable = true
          visible = true
        </image>
        <image x=572 y=216 w=44 h=47>
          name = LightNotOffCarDoor_LF
          draw_type = default
          visible = true
          floating = false
          image = LightNotOffCarDoor_LFC
        </image>
        <image x=574 y=258 w=42 h=41>
          name = LightNotOffCarDoor_LR
          draw_type = default
          image = LightNotOffCarDoor_LRC
          visible = true
        </image>
        <image x=666 y=216 w=45 h=47>
          name = LightNotOffCarDoor_RF
          draw_type = default
          image = LightNotOffCarDoor_RFC
          visible = true
        </image>
        <image x=666 y=258 w=43 h=41>
          name = LightNotOffCarDoor_RR
          draw_type = default
          image = LightNotOffCarDoor_RRC
          visible = true
          enable = true
        </image>
        <image x=615 y=309 w=54 h=47>
          name = LightNotOffCarDoor_T
          draw_type = default
          image = LightNotOffCarDoor_TC
          visible = true
        </image>
        <image x=610 y=173 w=62 h=39>
          name = LightNotOffCarDoor_H
          draw_type = default
          image = LightNotOffCar_Hood
          visible = false
        </image>
        <image x=543 y=30 w=199 h=147>
          name = LightNotOffCar_LowBeam
          draw_type = default
          image = LightNotOffCar_LowBeam
          visible = false
        </image>
        <image x=508 y=64 w=273 h=110>
          name = LightNotOffCar_HighBeam
          draw_type = default
          image = LightNotOffCar_HighBeam
          visible = false
        </image>
        <image x=592 y=216 w=25 h=131>
          name = LightNotOffCar_TurnLeft_DC
          draw_type = default
          image = LightNotOffCar_TurnLeft_DC
          visible = false
        </image>
        <image x=587 y=209 w=30 h=138>
          name = LightNotOffCar_TurnLeft_DO
          draw_type = default
          image = LightNotOffCar_TurnLeft_DO
          visible = false
        </image>
        <image x=663 y=217 w=23 h=129>
          name = LightNotOffCar_TurnRight_PC
          draw_type = default
          image = LightNotOffCar_TurnRight_PC
          visible = false
        </image>
        <image x=663 y=210 w=29 h=136>
          name = LightNotOffCar_TurnRight_PO
          draw_type = default
          image = LightNotOffCar_TurnRight_PO
          visible = false
        </image>
        <image x=542 y=30 w=199 h=316>
          name = LightNotOffCar_PositionRC
          draw_type = default
          image = LightNotOffCar_PositionRC
          visible = false
          floating = false
        </image>
        <image x=542 y=30 w=199 h=316>
          name = LightNotOffCar_PositionRO
          draw_type = default
          image = LightNotOffCar_PositionRO
          visible = false
        </image>
      </image>
      <view x=0 y=0 w=1280 h=480>
        name = IGOFF_ICON_view
        visible = true
        <image x=426 y=13 w=42 h=42>
          name = IGOFF_ICON_DoorOpen
          draw_type = default
          image = ICON_DoorOpen
          visible = false
        </image>
        <image x=474 y=13 w=42 h=42>
          name = IGOFF_ICON_TrunLeft
          draw_type = default
          image = ICON_TrunLeft
          visible = false
        </image>
        <image x=521 y=13 w=42 h=42>
          name = IGOFF_ICON_FrontFog
          draw_type = default
          image = ICON_FrontFog
          visible = false
        </image>
        <image x=570 y=13 w=42 h=42>
          name = IGOFF_ICON_RearFog
          draw_type = default
          image = ICON_RearFog
          visible = false
        </image>
        <image x=618 y=13 w=42 h=42>
          name = IGOFF_ICON_LowBeam
          draw_type = default
          image = ICON_LowBeam
          visible = false
        </image>
        <image x=666 y=13 w=42 h=42>
          name = IGOFF_ICON_HighBeam
          draw_type = default
          image = ICON_HighBeam
          visible = false
        </image>
        <image x=714 y=13 w=42 h=42>
          name = IGOFF_ICON_SideMarker
          draw_type = default
          image = ICON_SideMarker
          visible = false
        </image>
        <image x=762 y=13 w=42 h=42>
          name = IGOFF_ICON_TrunRight
          draw_type = default
          image = ICON_TrunRight
          visible = false
        </image>
        <image x=426 y=57 w=42 h=42>
          name = IGOFF_ICON_BatteryThermalRunaway
          draw_type = default
          image = ICON_BatteryThermalRunaway
          visible = false
        </image>
        <image x=474 y=57 w=42 h=42>
          name = IGOFF_ICON_Antitheft
          draw_type = default
          image = ICON_Antitheft
          visible = false
        </image>
        <image x=618 y=57 w=42 h=42>
          name = IGOFF_ICON_EPBWork
          draw_type = default
          image = ICON_EPBWork
          visible = false
        </image>
        <image x=666 y=57 w=42 h=42>
          name = IGOFF_ICON_EPBFault
          draw_type = default
          image = ICON_EPBFault
          visible = false
        </image>
        <image x=1145 y=334 w=42 h=42>
          name = IGOFF_ICON_HoodOpen
          draw_type = default
          image = ICON_HoodOpen
          visible = false
        </image>
        <image x=1195 y=334 w=42 h=42>
          name = IGOFF_ICON_TrailDoorOpen
          draw_type = default
          image = ICON_TrailDoorOpen
          visible = false
        </image>
      </view>
      <view x=0 y=0 w=1280 h=480>
        name = IgOff_Popups_view
        visible = true
        <image x=489 y=365 w=302 h=54>
          name = IgOff_PopupsBg54
          draw_type = default
          image = Motormeter_PopupsBg54_2
          visible = false
        </image>
        <image x=489 y=365 w=302 h=79>
          name = IgOff_PopupsBg79
          draw_type = default
          image = Motormeter_PopupsBg79_2
          visible = false
        </image>
        <label x=489 y=365 w=302 h=54>
          name = IgOff_PopupsText
          style:normal:text_color = #0D1316
          style:normal:font_size = 29
          style:normal:font_name = default
          visible = false
          text = 未发现合法钥匙
        </label>
      </view>
    </view>
    <view x=0 y=0 w=100 h=100>
      self_layout = default(x=0,y=0,w=100%,h=100%)
      name = charging_page
      visible = true
      <image x=0 y=0 w=1280 h=480>
        name = ChargingBg
        draw_type = default
        image = ChargingBg2
        visible = true
      </image>
      <view x=0 y=0 w=1280 h=480>
        name = ChargeStatus_view
        visible = true
        <image x=288 y=112 w=672 h=281>
          name = ChargingCar
          draw_type = default
          image = ChargingCar_EV1
          visible = true
        </image>
        <label x=84 y=225 w=178 h=42>
          name = ChargeStatus_Text
          style:normal:font_size = 42
          style:normal:font_name = default
          style:normal:text_color = #000000
          style:normal:text_align_h = center
          opacity = 255
          text = 充电线已连接
        </label>
        <image x=493 y=233 w=263 h=101>
          name = ChargingBatBar
          draw_type = default
          image = ChargingBatBar_G0
          visible = true
        </image>
        <label x=562 y=136 w=125 h=112>
          name = ChargingSOC_dat
          style:normal:font_size = 112
          style:normal:font_name = Poppins_Regular
          style:normal:text_color = #000000
          visible = true
          text = 0
        </label>
        <label x=654 y=183 w=24 h=48>
          name = ChargingSOC_unit
          style:normal:font_size = 48
          style:normal:font_name = Poppins_Light
          style:normal:text_align_h = left
          style:normal:text_color = #2C2C2C
          text = %
        </label>
        <image x=22 y=447 w=31 h=21>
          name = BatterySoc_ICON
          draw_type = default
          image = BatterySoc_ICONy
          visible = false
        </image>
        <label x=65 y=442 w=93 h=32>
          name = BatRange_text_EV
          style:normal:font_size = 32
          style:normal:font_name = default
          style:normal:text_color = #2C2C2C
          style:normal:text_align_h = right
          opacity = 191
          visible = false
          text = 续航
        </label>
        <label x=65 y=442 w=93 h=32>
          name = BatRange_text_PHEV
          style:normal:font_name = default
          style:normal:text_color = #2C2C2C
          style:normal:text_align_h = right
          opacity = 191
          visible = true
          style:normal:font_size = 32
          text = 纯电续航
        </label>
        <label x=162 y=437 w=76 h=42>
          name = BatRange_dat
          style:normal:font_size = 42
          style:normal:font_name = Poppins_Regular
          style:normal:text_color = #0D1316
          style:normal:text_align_h = center
          opacity = 255
          visible = true
          text = 0
        </label>
        <label x=240 y=446 w=35 h=30>
          name = BatRange_unit
          style:normal:font_size = 30
          style:normal:font_name = Poppins_Light
          style:normal:text_color = #0D1316
          style:normal:text_align_h = left
          opacity = 191
          visible = true
          text = km
        </label>
        <label x=314 y=442 w=68 h=32>
          name = TotalRange_text
          style:normal:font_size = 32
          style:normal:font_name = default
          style:normal:text_color = #2C2C2C
          style:normal:text_align_h = right
          opacity = 191
          visible = true
          text = 总续航
        </label>
        <label x=385 y=437 w=76 h=42>
          name = TotalRange_dat
          style:normal:font_size = 42
          style:normal:font_name = Poppins_Regular
          style:normal:text_color = #0D1316
          style:normal:text_align_h = center
          opacity = 255
          visible = true
          text = 0
        </label>
        <label x=464 y=446 w=35 h=30>
          name = TotalRange_unit
          style:normal:font_size = 30
          style:normal:font_name = Poppins_Light
          style:normal:text_color = #0D1316
          style:normal:text_align_h = left
          opacity = 191
          visible = true
          text = km
        </label>
        <image x=1045 y=160 w=19 h=17>
          name = ChrgRemainTim_ICON
          draw_type = default
          image = ChrgRemainTim_ICON2
          visible = false
        </image>
        <label x=1069 y=156 w=127 h=27>
          name = ChrgRemainTim_text
          style:normal:font_size = 27
          style:normal:font_name = default
          style:normal:text_color = #2C2C2C
          style:normal:text_align_h = left
          opacity = 255
          visible = false
          text = 预计充满时间：
        </label>
        <label x=1045 y=179 w=70 h=50>
          name = ChrgRemainTimHour_dat
          style:normal:font_size = 50
          style:normal:font_name = Poppins_Regular
          style:normal:text_color = #000000
          style:normal:text_align_h = left
          opacity = 255
          visible = false
          text = 0
        </label>
        <label x=1072 y=191 w=44 h=32>
          name = ChrgRemainTimHour_unit
          style:normal:font_size = 32
          style:normal:font_name = default
          style:normal:text_color = #2C2C2C
          style:normal:text_align_h = center
          opacity = 191
          visible = false
          text = 小时
        </label>
        <label x=1121 y=179 w=44 h=50>
          name = ChrgRemainTimMinute_dat
          style:normal:font_size = 50
          style:normal:font_name = Poppins_Regular
          style:normal:text_color = #000000
          style:normal:text_align_h = left
          opacity = 255
          visible = false
          text = 00
        </label>
        <label x=1170 y=191 w=44 h=32>
          name = ChrgRemainTimMinute_unit
          style:normal:font_size = 32
          style:normal:font_name = default
          style:normal:text_color = #2C2C2C
          style:normal:text_align_h = left
          opacity = 191
          visible = false
          text = 分钟
        </label>
        <image x=1046 y=256 w=18 h=14>
          name = ChrgPower_ICON
          draw_type = default
          image = ChrgPower_ICON2
          visible = false
        </image>
        <label x=1069 y=249 w=89 h=27>
          name = ChrgPower_text
          style:normal:font_size = 27
          style:normal:font_name = default
          style:normal:text_color = #2C2C2C
          style:normal:text_align_h = left
          opacity = 255
          visible = false
          text = 充电功率：
        </label>
        <label x=1044 y=272 w=124 h=50>
          name = ChrgPower_dat
          style:normal:font_size = 50
          style:normal:font_name = Poppins_Regular
          style:normal:text_color = #000000
          style:normal:text_align_h = left
          opacity = 255
          visible = false
          text = 0.0
        </label>
        <label x=1101 y=285 w=35 h=32>
          name = ChrgPower_unit
          style:normal:font_size = 32
          style:normal:font_name = Poppins_Light
          style:normal:text_color = #2C2C2C
          style:normal:text_align_h = left
          opacity = 191
          visible = false
          text = kW
        </label>
      </view>
      <view x=0 y=0 w=1280 h=480>
        name = Chg_ICON_view
        visible = true
        <image x=426 y=13 w=42 h=42>
          name = Chg_ICON_DoorOpen
          draw_type = default
          image = ICON_DoorOpen
          visible = false
        </image>
        <image x=474 y=13 w=42 h=42>
          name = Chg_ICON_TrunLeft
          draw_type = default
          image = ICON_TrunLeft
          visible = false
        </image>
        <image x=521 y=13 w=42 h=42>
          name = Chg_ICON_FrontFog
          draw_type = default
          image = ICON_FrontFog
          visible = false
        </image>
        <image x=570 y=13 w=42 h=42>
          name = Chg_ICON_RearFog
          draw_type = default
          image = ICON_RearFog
          visible = false
        </image>
        <image x=618 y=13 w=42 h=42>
          name = Chg_ICON_LowBeam
          draw_type = default
          image = ICON_LowBeam
          visible = false
        </image>
        <image x=666 y=13 w=42 h=42>
          name = Chg_ICON_HighBeam
          draw_type = default
          image = ICON_HighBeam
          visible = false
        </image>
        <image x=714 y=13 w=42 h=42>
          name = Chg_ICON_SideMarker
          draw_type = default
          image = ICON_SideMarker
          visible = false
        </image>
        <image x=762 y=13 w=42 h=42>
          name = Chg_ICON_TrunRight
          draw_type = default
          image = ICON_TrunRight
          visible = false
        </image>
        <image x=235 y=57 w=42 h=42>
          name = Chg_ICON_ChargingLine
          draw_type = default
          image = ICON_ChargingLine
          visible = false
        </image>
        <image x=283 y=57 w=42 h=42>
          name = Chg_ICON_ChargingStatus
          draw_type = default
          image = ICON_ChargingStatus
          visible = false
        </image>
        <image x=332 y=57 w=42 h=42>
          name = Chg_ICON_BatteryHeat
          draw_type = default
          image = ICON_BatteryHeat
          visible = false
        </image>
        <image x=426 y=57 w=42 h=42>
          name = Chg_ICON_BatteryThermalRunaway
          draw_type = default
          image = ICON_BatteryThermalRunaway
          visible = false
        </image>
        <image x=474 y=57 w=42 h=42>
          name = Chg_ICON_Antitheft
          draw_type = default
          image = ICON_Antitheft
          visible = false
        </image>
        <image x=618 y=57 w=42 h=42>
          name = Chg_ICON_EPBWork
          draw_type = default
          image = ICON_EPBWork
          visible = false
        </image>
        <image x=666 y=57 w=42 h=42>
          name = Chg_ICON_EPBFault
          draw_type = default
          image = ICON_EPBFault
          visible = false
        </image>
        <image x=1145 y=334 w=42 h=42>
          name = Chg_ICON_HoodOpen
          draw_type = default
          image = ICON_HoodOpen
          visible = false
        </image>
        <image x=1195 y=334 w=42 h=42>
          name = Chg_ICON_TrailDoorOpen
          draw_type = default
          image = ICON_TrailDoorOpen
          visible = false
        </image>
      </view>
      <view x=0 y=0 w=1280 h=480>
        name = Chg_Popups_view
        visible = true
        <image x=489 y=365 w=302 h=54>
          name = Chg_PopupsBg54
          draw_type = default
          image = Motormeter_PopupsBg54_2
          visible = false
        </image>
        <image x=489 y=365 w=302 h=79>
          name = Chg_PopupsBg79
          draw_type = default
          image = Motormeter_PopupsBg79_2
          visible = false
        </image>
        <label x=489 y=365 w=302 h=54>
          name = Chg_PopupsText
          style:normal:text_color = #0D1316
          style:normal:font_size = 29
          style:normal:font_name = default
          visible = false
          text = 未发现合法钥匙
        </label>
      </view>
    </view>
    <view x=0 y=0 w=100 h=100>
      self_layout = default(x=0,y=0,w=100%,h=100%)
      name = retain_page
      visible = true
    </view>
  </pages>
</window>

JSON 已写入 logs/P1-home_window-tree.json
```
