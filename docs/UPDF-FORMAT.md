# UPDF 容器格式与 ROMA 资源文件系统

> 对象：`extracted/instrument/{v1_06,v1_09,v3_0_14}/update.bin`
> 工具：`scripts/parse_updf.py`、`scripts/roma_extract.py`
> 原始输出：`logs/P1-parse_updf.log`、`logs/updf-*.json`、`logs/roma-*.json`

## 1. 容器总览

`update.bin` 是 UPDF v3 容器，固定布局：

```
0x000000 ┌──────────────────────────────┐
         │ UPDF 头 (0x24 字节)           │
0x000024 │ 条目表 (12 字节 × N + 终止符) │
0x00003C │ 0xFF 填充                     │
0x040000 │ 主固件块（未登记在条目表）      │  ← 由头部 0x1C/0x20 描述
   ...   │ 0xFF 填充                     │
0x3C0000 │ BANI 块（图标/JPEG 位图）      │
0x4C0000 │ ROMA 块（AWTK 资源文件系统）    │
   文件尾 └──────────────────────────────┘
```

> 之前被误认为"间隙"的 0x3C–0x3C0000 区域，实际由两段组成：
> `0x3C–0x40000` 是 0xFF 填充（262 084 字节），`0x40000` 起是**主固件块**。
> 详见 §4。

## 2. 头部（0x00–0x23）

| 偏移 | 宽度 | 类型 | 含义 | v1_06 / v3_0_14 | v1_09 |
|---|---|---|---|---|---|
| 0x00 | 4 | char[4] | 魔数 `"UPDF"` | `55 50 44 46` | 同 |
| 0x04 | 4 | u32 LE | 格式版本 | `3` | `3` |
| 0x08 | 4 | u32 LE | 文件总大小 | `0x0134A7C0` (20 228 032) | `0x02AA55C0` (44 717 504) |
| 0x0C | 4 | u32 LE | **校验/未知** | `0x4B987670` | `0x09D1B4BD` |
| 0x10 | 8 | char[8] | 硬件型号串 | `"HV10410S"` | `"HV10411S"` |
| 0x18 | 4 | u32 LE | 主固件块首指令 | `0xE59FF030` | `0xE59FF030` |
| 0x1C | 4 | u32 LE | 主固件块起始偏移 | `0x00040000` | `0x00040000` |
| 0x20 | 4 | u32 LE | 主固件块大小 | `0x0028BB2C` (2 669 356) | `0x0028C2E7` (2 671 335) |

- `0x08` 与文件实际大小**完全一致**，可直接用来判包完整性。
- `0x18 = 0xE59FF030` 是合法 ARM 指令
  `ldr pc, [pc, #0x30]`（小端字节 `30 F0 9F E5`），即主固件块第一条指令。
- `0x10` 的两个型号串与 `mcuapp.bin` 里的 `F410S` / `F411S` 一一对应
  （见 `docs/MCU.md`），说明**这是两个硬件变体的包，不是新旧版本**。
- `0x0C` 的算法**已解（T9）**：CRC-32/MPEG-2，校验域=整个文件、字段置零。
  > **更正**：早期写「算法未解出，已排除 crc32…」——排除的是 zlib 的反射版本；
  > 本算法非反射且不取反，见 §7 历史记录与 `docs/analysis/T9-checksum.md`。

## 3. 条目表（0x24 起）

每条 12 字节：

```
+0x00 char name[4]   // "BANI" / "ROMA"，NUL 补齐
+0x04 u32  offset   // 相对文件起点
+0x08 u32  size
```

读到 `offset == 0xFFFFFFFF` 为止。三个包都只有 2 条：

| 条目 | v1_06 / v3_0_14 | v1_09 |
|---|---|---|
| BANI offset / size | `0x3C0000` / `0xB5C90` (744 592) | `0x3C0000` / `0x9D068` (643 176) |
| ROMA offset / size | `0x4C0000` / `0xE8A7C0` (15 247 296) | `0x4C0000` / `0x25E55C0` (39 736 768) |

校验：

- ROMA 的 `offset + size` **恰好等于文件尾**（v1_06 `0x4C0000+0xE8A7C0=0x134A7C0`，
  v1_09 `0x4C0000+0x25E55C0=0x2AA55C0`），说明 ROMA 是最后一块。
- 两个条目**无重叠**、均在文件内。
- 0x3C 起为 `0xFFFFFFFF` 终止符，其后到 0x40000 全为 `0xFF`。

## 4. 未登记的主固件块（原"0x62F98 间隙"的答案）

条目表里没有这一块，但头部 `0x1C`/`0x20` 明确描述它：

| 项 | v1_06 | v1_09 |
|---|---|---|
| 起始 | `0x00040000` | `0x00040000` |
| 大小（头 0x20） | `0x28BB2C` | `0x28C2E7` |
| 结束 | `0x2CBB2C` | `0x2CC2E7` |
| 首指令 | `ldr pc,[pc,#0x30]` | 同 |
| 内容 | FreeRTOS + AWTK + EasyFlash + zlib/unzip | 同 |

块内明文可见的构建路径：

```
F:\AllProject\F710C\20221102_BSP_AMT630HV100_emmc_HS\amt630hV100-sdk-beta\
amt630hv100-freertos_F710C_8.8\lib\awtk\awtk\src\...
F:\1_Project\F411S\amt630hv100-freertos_F411S_1.0_8.8\FreeRTOS-Plus\...
```

以及 `AWTK Simulator`、`awtk_global.c`、`ui_loader_xml.c`、`assets_manager.c`、
`FreeRTOS_POSIX_pthread_mutex.c` 等符号。

**结论：这是 HMI 主程序（AMT630HV100 上的 FreeRTOS + AWTK 应用），
长度由头部 0x20 给出，不是填充。** 块尾到 0x3C0000 之间才是 0xFF 填充
（v1_06 1 000 660 字节，v1_09 998 681 字节）。

## 5. BANI 块

偏移 `0x3C0000`，头部 0x38 字节后紧跟 JPEG 流：

| 偏移 | 值（v1_06） | 值（v1_09） | 解释 |
|---|---|---|---|
| +0x00 | `"BANI"` | `"BANI"` | 魔数 |
| +0x04 | 0 | 0 | — |
| +0x08 | 0 | 0 | — |
| +0x0C | `0x51` (81) | `0x5A` (90) | **条目数 = JPEG SOI 个数**（已核对：v1_06 81 个、v1_09 90 个） |
| +0x10 | `0x500` (1280) | `0x500` | 屏宽 |
| +0x14 | `0x1E0` (480) | `0x1E0` | 屏高 |
| +0x18 | `0x1E` (30) | `0x1E` | 帧率 `[推测]`（T12：90 帧 ÷ 30fps = 3 s，但无代码证据） |
| +0x1C | 0 | 0 | — |
| +0x20 | `0xB5C90` | `0x9D068` | 块总大小（与条目表一致） |
| +0x24 | `0x3D7726A0` | `0x84DC4C69` | **CRC-32/MPEG-2**（T12 已解；早期“算法未知”） |
| +0x28 | 0 | 0 | — |
| +0x2C | 0 | 0 | — |
| +0x30 | `0x1800` | `0x0F38` | **首帧跨度**（T12 已解：`0x38 + 值` = 第二帧 SOI） |
| +0x34 | 0 | 0 | — |
| +0x38 | `FF D8 FF E0 00 10 4A 46 49 46` | 同 | JFIF JPEG 起点 |

尾部以 JPEG EOI `FF D9` 收尾并按 4/16 字节填充。
即 **BANI = "一张屏 1280×480 上的 81/90 张 JPEG 位图"**，内容应为开机/升级图标。

## 6. ROMA 块

偏移 `0x4C0000`：

```
+0x00 char magic[4] "ROMA"
+0x04 u32  file_count
+0x08 u32  total_size      // == UPDF 条目里的 size
+0x0C u32  checksum        // 算法未知
+0x10 条目表，每条 72 字节:
        char path[64]      // UTF-8，NUL 补齐，如 "assets/default/raw/ui/home_window.bin"
        u32  offset        // 相对 ROMA 起点
        u32  size
数据区从 16 + 72*count 开始
```

实测：

| 项 | v1_06 / v3_0_14 | v1_09 |
|---|---|---|
| file_count | 558 | 846 |
| total_size | 0xE8A7C0 (15 247 296) | 0x25E55C0 (39 736 768) |
| checksum 域 | `0xE240ABFD` | `0x9E722851` |
| 表结束 | 0x9D00 (40 192) | 0xEE00 (60 928) |
| 表结束 == 首文件 offset | ✅ | ✅ |
| 所有文件 offset % 32 | 0 | 0 |
| 文件重叠 | 无 | 无 |
| 对齐空隙合计 | 18 478 字节（最大 63） | 28 450 字节（最大 63） |
| 尾部余量 | 32 字节 | 32 字节 |

**结论：ROMA 是无压缩、无索引区冗余的平铺文件系统；每个文件 **64 字节对齐**，
文件之间的零头是填充，不是数据。**
> **T14 更正**：早期写的"32 字节对齐"不准确。按 `next = prev + align32(size)`
> 重算只有 416/845 命中；按 **64** 是 845/845。32 只是 64 的弱化版，
> 当 `size % 64 ≥ 32` 时两者结果不同。详见 `docs/analysis/T14-repack.md` §1.1。

解包器 `scripts/roma_extract.py` 已做路径穿越防护。

## 7. 校验和现状（T9/T12 已全部解出）

| 校验域 | 值 | 状态 |
|---|---|---|
| UPDF 头 0x0C | `0x4B987670` / `0x09D1B4BD` | ✅ **CRC-32/MPEG-2**，整文件、字段置零 |
| BANI +0x24 | `0x3D7726A0` / `0x84DC4C69` | ✅ **CRC-32/MPEG-2**，整个 BANI 块、字段置零 |
| ROMA +0x0C | `0xE240ABFD` / `0x9E722851` | ✅ **CRC-32/MPEG-2**，整个 ROMA 块、字段置零 |

算法参数：poly `0x04C11DB7`（非反射/MSB-first）、init `0xFFFFFFFF`、xorout `0`。
修复顺序 **BANI → ROMA → UPDF**（由内到外）。工具：`scripts/updf_checksum.py --fix --all`。

> **历史记录**：本节早期写「算法未知」，并排除了 crc32/adler32/累加等。
> 排除并没有错——T1 试的是 zlib 的**反射 + 最终取反**版本，而本算法是
> **非反射且不取反**，数值完全不同。T9 从固件里的 CRC 函数
> （vaddr `0x200B4228`，表在 `0x2023D818`）反推出参数后一次命中 4/4。
> 详见 `docs/analysis/T9-checksum.md`、`T12-bani-checksum.md`。

## 8. 复现

```bash
python3 scripts/parse_updf.py extracted/instrument/v1_09/update.bin \
        --json logs/updf-v1_09.json
python3 scripts/roma_extract.py extracted/instrument/v1_09/update.bin \
        --extract extracted/instrument/v1_09/roma --dump-header logs/roma-v1_09.json
```

## 9. 三版本对比

| 项 | v1_06 | v1_09 | v3_0_14 |
|---|---|---|---|
| 文件大小 | 20 228 032 | 44 717 504 | 20 228 032 |
| 硬件串 | HV10410S | HV10411S | HV10410S |
| 主固件块大小 | 0x28BB2C | 0x28C2E7 | 0x28BB2C |
| BANI 条目/大小 | 81 / 744 592 | 90 / 643 176 | 81 / 744 592 |
| ROMA 文件数/大小 | 558 / 15 247 296 | 846 / 39 736 768 | 558 / 15 247 296 |
| 与 v1_06 逐字节相同 | — | 否 | **是** |

`v3_0_14` 与 `v1_06` 完全相同（两个块的 md5 均一致），只是外层文本不同。
