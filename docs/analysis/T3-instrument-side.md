# T3: 仪表侧 INSTRUMENT_THEME 处理

> 对象：`extracted/instrument/v1_09/update.bin` 主固件块（`0x40000` 起，2,671,335 B，
> AMT630HV100 + FreeRTOS + AWTK）与 `mcuapp.bin`（209,792 B，Cortex-M Thumb）。
> 工具：`scripts/t3_arm_xref.py`、`scripts/t3_arm_dis.py`、capstone 5.0.7。
> 原始输出：`docs/analysis/logs/T3-scan-notes.txt`、`T3-disasm-*.txt`。
> **状态：部分完成。0x53F 的接收入口未定位，见"未完成"。**

## 结论（先看这里）

1. **ROMA 只有一套主题、一套样式表**：`assets/` 下只有 `default/`，`__assets_default.inc`
   里 `assets_init_default()` 只 `assets_manager_preload(am, ASSET_TYPE_STYLE, "default")`；
   样式文件只有 `assets/default/raw/styles/default.bin`（32,156 B），其状态名是控件状态
   （normal / pressed / over / disable / focused），不含日/夜两套调色板。
2. **固件里没有任何"主题名"**：全块 37 处 `theme` 字符串全部属于 AWTK 库函数名/断言，
   没有 `night` / `day` / 第二套主题名；`darkblue` 等是 AWTK 内置 CSS 颜色名。
   `theme_set(theme_default_create(NULL))` 只有一处（`0x166208`，tk 初始化链），跑一次默认主题。
3. **日夜切换是运行时换图片变体**：UI 刷新函数读全局结构 `0x2207def8` 的
   `byte[+0x68] & 0x3f`，`cmp == 1` 选资源名后缀 `1`，否则选后缀 `2`。
   已确认成对资源：`DrivingBg1/2`、`DrivingBg_OneLane1/2`、`DrivingBg_ThreeLane1/2`、
   `ChargingBg1/2`、`PWR_Bg1/2`、`DrivingBgAdorn_B1/2`，以及 `TirePressure_black*/red*`。
4. **0x53F 没有以任何立即数形式出现在仪表侧**：主固件块与 `mcuapp.bin` 都没有
   `0x53f` 常量、没有 `0x53F`/`1343` 字符串、没有 CAN 相关字符串或驱动。
   因此"仪表从 CAN 收 0x53F"这一步的代码入口**没有找到**（见未完成）。

## 判定标准的一句话回答

> **改 `INSTRUMENT_THEME` 只能切日夜配色（换一套图片/颜色），不能切换整套 ROMA 皮肤。**

- "不能切皮肤"——**高置信**：只有一套 theme 目录与一份 style 资产，且固件里不存在
  任何第二套主题名，AWTK 的 `theme_set` 也无法指向不存在的样式文件。
- "就是日夜配色"——**中置信**：观察到 `1/2` 二元选择驱动成对图片资源，
  但尚未把 0x53F 的 bit15 追到 `byte[+0x68]` 这一字段（链路断点见下）。

## 1. ROMA 主题目录验证

| 检查项 | 结果 |
|---|---|
| `roma/assets/` 顶层 | `__assets_default.inc` + `default/`，**没有** `night/`、`dark/`、`day/` |
| `default/` 下 | `raw/{fonts,images,styles,ui}`，共 830 个文件 |
| `styles/` | 只有 `default.bin`（32,156 B） |
| `__assets_default.inc` | `assets_init_default()` 仅 `assets_manager_preload(am, ASSET_TYPE_STYLE, "default")` |
| `default.bin` 状态名 | normal / pressed / over / disable / focused / combobox_down / scroll_down 等 |
| UI `.bin` 的 `theme` 属性 | 无（`home_window.bin` / `upgrade_window.bin` 均无 `theme=` 键） |

AWTK 的换肤语义是"换样式资源名"（`theme_set(name)` → 加载 `styles/<name>.bin`）。
只有 `default.bin` 一份，任何 `theme_set("其它名")` 都会查不到资源而回退默认。
**结论：ROMA 侧没有第二套皮肤可切。**

## 2. 0x53F 接收处理：定位进展

### 已确定的前提

- 镜像加载基址 **0x20000000**：字面量槽 `0x18aa84` 存 `0x20284dac`，
  而该值正是字符串 `DrivingBg1` 的文件偏移 `0x284dac` 加基址。
  于是 **file offset == vaddr − 0x20000000**，全文可用字面量池交叉引用。
- 主固件块是 **ARM（A32）**，不是 Thumb；`mcuapp.bin` 是 **Cortex-M Thumb**
  （向量表：SP=`0x10010000`，Reset=`0x0001a5a8`）。

### 搜索与结果（全部为否）

| 搜法 | 结果 |
|---|---|
| 字符串 `0x53f` / `0x53F` / `1343` / `INSTRUMENT` | 主固件块 0 处；整个 `update.bin` 的 ASCII `53F` 也是 0 处 |
| dword 立即数 `0x0000053f` | 0 处 |
| halfword `3f 05` | 主固件块仅 3 处（`0x10bbc0`、`0x110c0b`、`0x1cfe13`），均为指令字节 |
| `MOVW #0x53f` | 2 处（`0x521dc` → 传参 `0x5b808`；`0xccda8` → 传参 `0xc80f4`），反汇编确认非收帧分发 |
| 位域提取 `UBFX/SBFX` lsb≥15 且 width≤4 | 全镜像 667,833 条指令中 0 处 |
| 连续 u16（0x100–0x7FF）猜 CAN ID 表 | 44 段候选，无一段含 0x53F；升序表 `0x34dc0`、`0x12eae4` 均非 ID 表 |
| `mcuapp.bin` Thumb 全量（100,856 条） | 含 `#0x53f` 的指令 2 处，都是 `blx` 目标地址巧合，不是常量 |
| CAN/MCU 驱动字符串（`can.c`、`CAN`、`mailbox`） | 主固件块无 CAN 相关字符串；只有 `uart.c/spi.c/i2c.c` 等 Arkmicro 板级文件 |

### 已排除的路径

1. **不是立即数比较**——三种位宽的东西南北向都扫过，`0x53F` 在仪表侧不存在字面量。
2. **不是"ID 表里查 0x53F"**——猜表扫描的 44 段候选都不含该值。
3. **不是 SoC 直接收 CAN**——主固件块没有任何 CAN 驱动字符串或 ID 常量，
   板级只有 UART/SPI/I2C；更可能是 **显示 MCU（mcuapp）解 CAN，再把已解码信号交给 SoC**
   `[推测]`，但 mcuapp 侧同样没有 0x53F 常量，所以也不是"mcuapp 里查 ID 表"这么简单。

**断点**：不知道 MCU↔SoC 这条链路上"主题"是以什么形式传的（是否带 ID、是否就是
`struct+0x68` 的位域），需要下一步从 UART 接收任务或 `struct+0x68` 的写入方切进去。

## 3. 值 1 / 2 分别触发什么

### 观察到的机制（已在 3 个独立函数中重复验证）

模式固定为：

```
ldr  r0, [pc, #imm]      ; r0 = 0x2207def8（RAM 全局结构）
ldrb r0, [r0, #0x68]
ands rX, r0, #0x3f       ; 取低 6 bit
cmp  rX, #1
bne  <用后缀 2>
     <用后缀 1>
bl   0x1b7c7c            ; widget_set_image(widget, name)
```

| 函数 | 资源对 | 判据位置 |
|---|---|---|
| `0x189ab8` | `DrivingBg1/2`、`DrivingBg_OneLane1/2`、`DrivingBg_ThreeLane1/2`、`DrivingBgAdorn_B1/2` | `0x189d78`（取值）、`0x189e0c`（比较）、`0x189e14/0x189e20`（两条资源） |
| `0x19de58` | `ChargingBg1/2` | `0x19dee8`、`0x19df18`、`0x19df20/0x19df2c` |
| `0x1a20f8` | `PWR_Bg1/2` | `0x1a2188`、`0x1a2194`、`0x1a219c/0x1a21ac` |

- **没有调用 `theme_set()` 做换肤**：该函数只出现在初始化链（`0x1660b8`），参数是
  `theme_default_create(NULL)`，与 0x53F 无关。
- **没有观察到转发给显示模组 MCU**：SoC 侧没有找到把该值写回 UART 的路径 `[未验证]`。
- 除图片外，同一批函数还会按该值切换颜色/可见性（`style:normal:*` 属性与
  `widget_set_style_str`），但这属于**运行时改属性**，不是加载另一套样式表。

## 4. 值 0 与 3–7 会怎样

- 代码只有 `cmp rX, #1` + `bne` 的单点判断：**值 == 1 → 变体 1；其余任何值 → 变体 2**。
- 没有范围检查、没有查表越界、没有未定义状态：`0`、`3..7` 都落进"否则"分支，
  等价于走变体 2。**不会崩溃**。
- 注意这里取的是 `& 0x3f`（6 bit），若 theme 真占 3 bit，则高位可能被同字节的其它
  信号影响 `[推测]` —— 这也是下一步要确认的点之一。

## 5. 与 T1/T2 的衔接

| 项 | T1/T2 | T3 |
|---|---|---|
| 0x53F / bit15 / 3 bit | 车机侧已确认 | 仪表侧**未找到**该常量 |
| 换肤方式 | 未知（T2 未答） | **运行时换图片变体**，非 ROMA 皮肤 |
| 可切皮肤？ | — | **否**，只有一套 `default` 主题 |

## 未完成 / 下次接续点

1. **0x53F 的接收入口未定位**。卡点：仪表侧没有该常量，也没有 CAN 驱动字符串。
   下次建议从 `mcuapp.bin` 的 UART 发送结构入手，或直接找 SoC 侧 UART 接收任务
   （板级 `uart.c` 的 RX 回调），看它把收到的字节写进哪个 RAM 结构。
2. **`struct 0x2207def8 +0x68` 的写入方未定位**。已对本结构做了 `str/strh/strb`
   基址可追溯扫描，命中 0 处——说明它不是被直接写的，可能经 `memcpy` 或指针别名
   （`r0 = struct + off` 后再写）。下次可搜 `memcpy` 目标为该地址的调用点。
3. **`+0x68` 里 theme 占哪几位未定**。当前只能确认"整字节 & 0x3f == 1 → 变体 1"。
4. **未验证值 0/3–7 在真机上的表现**（T3 为纯静态分析，未连设备）。
5. ~~**`mcuapp.bin` 的字符串是混淆的**（部分可读、部分形如 `-]%]^E`）~~
   **—— 此条已作废（T7 更正）。`mcuapp.bin` 的字符串全部是明文**，
   `Z410S00600HA0240003F411S--SBH--27139674`、`App Start Wakeup %d~~~ %08x`、
   `GDC Startup Error~~!`、`IO IS LOCK !!!` 都能直接读；`strings` 抓到的
   `-]%]^E` / `c@cAdE` 只是**代码/数据区字节被误当成串**。
   `[未解]` 真正的问题是**代码区被编码**（无正常 push/bx lr 指令流），
   详见 `docs/analysis/T7-mcuapp-decrypt.md`。上条结论不受影响：
   `0x53F` 确实不在 mcuapp 的明文/可执行内容中，且因为代码区不可读，
   基于指令立即数的扫描本来就不可能命中。
