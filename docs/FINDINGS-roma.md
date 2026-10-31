# UPDF / ROMA 格式逆向（监督者独立验证）

> 来源：Codewhale 在 Claude 执行 P0 期间独立解析得出，数字已交叉验证。
> 你可以直接采信，但请用自己的脚本复核一遍，并把复核结果写进 `docs/UPDF-FORMAT.md`。
>
> **⚠️ 外部输入快照**：文中「checksum 算法未验证 / CRC32 待验证」是 P0 时点的状态。
> 三处校验已于 **T9/T12** 解出（CRC-32/MPEG-2），见 `docs/analysis/T9-checksum.md`
> 与 `T12-bani-checksum.md`；本文保留原貌不作改写。

样本：`仪表盘V1.09/update/instrument.zip` → `update.bin`（44,717,504 字节 = 0x02AA55C0）

## 1. UPDF 外层

```
偏移   长度  含义
0x00   4     magic "UPDF"
0x04   4     version = 3 (u32 LE)
0x08   4     total_size = 0x02AA55C0（等于文件长度，已核对）
0x0C   4     checksum? = 0x09D1B4BD（未验证算法）
0x10   8     型号串 "HV10411S"（8 字节定长，0x00 补齐）
0x18   4     ARM 指令 0xE59FF030（ldr pc,[pc,#0x30]）—— 疑似 ROM 入口跳转
0x1C   4     0x00040000
0x20   4     0x0028C2E7（未定，疑似 CRC 或标志）
0x24   起    条目表，每条 12 字节，0xFFFFFFFF 终止
```

条目表结构（已用偏移验证）：

```
0x24: "BANI" + offset(u32 LE)=0x003C0000 + size(u32 LE)=0x0009D068
0x30: "ROMA" + offset(u32 LE)=0x004C0000 + size(u32 LE)=0x025E55C0
0x3C: 0xFFFFFFFF ...（终止）
```

关系验证：
- ROMA: `0x4C0000 + 0x25E55C0 = 0x2AA55C0` = 文件总长，**精确收尾**
- BANI: `0x3C0000 + 0x9D068 = 0x45D068`，到 ROMA 起点 `0x4C0000` 之间有 `0x62F98` 字节间隙（待查：可能是对齐/padding/未登记块）
- BANI 块尾部 2 字节是 `FF D9`（JPEG EOI），块内 `BANI` 后有子结构：`42 41 4E 49 00 00 00 00 00 00 00 00 5A 00 00 00 00 05 00 00 E0 01 00 00 1E 00 00 00`

## 2. ROMA 内层：打包资源文件系统 ★ 核心

```
偏移(相对 ROMA)  长度   含义
0x00            4      magic "ROMA"
0x04            4      文件数量 n = 846 (u32 LE)
0x08            4      size = 0x025E55C0
0x0C            4      0x9E722851（CRC32 待验证）
0x10            起     文件表，每条 72 字节，共 n 条
0x10 + 72n      起     数据区
```

文件表条目（72 字节）：

```
+0x00  64 字节  路径，UTF-8，0x00 补齐
+0x40  4 字节   数据偏移 offset（u32 LE，**相对于 ROMA 起点**）
+0x44  4 字节   数据长度 size（u32 LE）
```

**自洽性验证**：表结束位置 = `16 + 846×72 = 60928 = 0xEE00`，
恰好等于第一个文件 `default.ttf` 的 offset，无空洞、无重叠。

已抽样核对到的魔数：
- `default.ttf` (offset 0xEE00, size 9,340,704) → `00 01 00 00 00` = TrueType
- `Poppins_*.ttf` 三个 → 同为 TTF
- `ADAS_ACCSetB.png` (0x96B3C0, 1223) → `89 50 4E 47 0D 0A 1A 0A` = PNG
- 末条 `audio/turnto_show_L7_100ms.wav` (0x25E3300, 8864) → 结束于 0x25E55A0，末尾 32 字节余量（可能是 CRC/对齐）

## 3. 资源构成统计（846 个文件，数据总量 37.8 MB）

按扩展名：
```
.png   822
.wav    16
.ttf     4
.bin     3
.inc     1
```

按目录：
```
822  assets/default/raw/images/**     仪表盘图标（主体）
  4  assets/default/raw/fonts/*.ttf   字体
  2  assets/default/raw/ui/*           UI 配置
  1  assets/default/raw/styles/*      样式
  1  assets/__assets_default.inc      资源注册表（很可能引用上面所有条目，值得优先读）
 16  audio/*.wav                      提示音（安全带、LDW、接管请求、转向等）
  3  .bin（未定位分类）
```

图标命名规律（对二次开发极有价值）：

```
assets/default/raw/images/xx/ADAS_<功能><状态>.png
状态后缀：B=Black/Dark  G=Green  Lv01  P=Purple  R=Red  Y=Yellow  Gy=Gray
例：ADAS_LaneDottedLineLB/LG/LR/LY   ADAS_Collision / CollisionOFF / CollisionRed
```

## 4. 给 P1 的具体建议

1. 先写通用提取器 `scripts/roma_extract.py`，从任意含 ROMA 的 `update.bin` 列出/导出文件，**保留原目录结构**到 `extracted/instrument/<ver>/roma/`。
2. 重点读 `assets/__assets_default.inc` —— 它多半是资源清单/哈希表，能解释图标如何被 HMI 引用。
3. 三个版本（V1.06 / V1.09 / V3.0.14）分别提取后做 diff：文件数、路径增删、单文件尺寸变化，产出 `docs/RESOURCE-DIFF.md`。这是判断"哪个包才是新版"的直接证据（`instrument_versions.txt` 与 `update_config.txt` 的版本号是矛盾的）。
4. 确认那个 `0x62F98` 字节间隙到底是什么（全 0xFF？还是未登记数据？）。
5. `instrument_versions.txt` 的内容与目录名不一致（例如目录叫 `仪表盘V1.09` 但里面写 `SW:V1.06`），把这个矛盾写进 `docs/OTA-FLOW.md`，不要试图"修正"它。

## 5. 一句话结论

**仪表盘的 822 个 UI 图标、4 个字体、16 个提示音全部以明文 PNG/TTF/WAV 存在，无加密、无压缩。** 这意味着二次开发可以从"替换资源 + 重新打包"这个最低成本的路径起步，不必先做代码级逆向。
