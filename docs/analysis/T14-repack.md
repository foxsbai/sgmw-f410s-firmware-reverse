# T14: ROMA 重打包与端到端流水线

> 对象：`extracted/instrument/{v1_06,v1_09,v3_0_14}/update.bin`
> 工具：`scripts/roma_repack.py`（重打包/替换/修 CRC）、
> `scripts/build_instrument.py`（端到端流水线）、`scripts/t14_e2e.py`（场景 A/B/C）
> **状态：M1 / M2 / M3 全部通过，链路已闭合。**

## 结论

- **M1 原样重建：byte-identical，3/3**（v1_06 558 条、v1_09 846 条、v3_0_14 558 条）。
  既验证了"从 ROMA 块重建"，也验证了"从解包目录重建"（v1_09，39,736,768 字节完全一致）。
- **M2 流水线：可用**。`build_instrument.py` 一条命令完成
  改资源 → 重打 ROMA → 重组 update.bin → 修三处 CRC → 重打 zip → 生成 md5.txt。
- **M3 场景 A / B / C：全部 PASS**（同大小替换、变大小替换、改 UI 布局）。
- **对任务描述的一处更正：对齐是 64 字节，不是 32 字节。** 见 §2。

## 1. ROMA 精确布局（实测）

```
ROMA 块（在 update.bin 内的偏移由 UPDF 条目表给出，v1_09 = 0x4C0000）
0x00  u32   magic "ROMA"
0x04  u32   文件数 n
0x08  u32   块大小 size（= 从本块起点算的整块长度）
0x0C  u32   CRC-32/MPEG-2（校验域=整块，自身置零）
0x10  条目表 n × 72B
         +0x00  char path[64]    UTF-8，NUL 补齐
         +0x40  u32  offset      相对 ROMA 起点，**64 字节对齐**
         +0x44  u32  size        真实文件长度
数据区起点 = align64(0x10 + 72n)
每个文件的起点 = 前一个起点 + align64(size)
条目之间、以及块尾，全部用 0xFF 填充
块大小 = 最后一个文件的起点 + align64(size)
```

### 1.1 对齐粒度实测：64，不是 32

任务描述里给的是「32 字节对齐」。按 32 重算会在约一半条目上偏 32 字节：

| 版本 | 条目数 | `next = prev + align64(size)` | `next = prev + align32(size)` |
|---|---:|---:|---:|
| v1_06 | 558 | **557/557 命中** | 256/557 |
| v1_09 | 846 | **845/845 命中** | 416/845 |
| v3_0_14 | 558 | **557/557 命中** | 256/557 |

原因：32 对齐只保证起点是 32 的倍数，而真实排布是 64；当 `size % 64` 落在 32–63 时，
两者结果不同。块尾同理：`size == align64(末文件 end)`，v1_09 恰好差 32 字节
（末文件 end 已 64 对齐，而 0x…5A0 也是 32 对齐，所以看起来像"补 32"）。

### 1.2 其他实测结论

- 条目**按 offset 升序**排列，与表顺序一致；无重复 offset。
- `data_start` 恰好等于 `0x10 + 72n`（两版本都 64 对齐）；若某版本 n 使其不对齐，
  本工具会填 0xFF 到下一个 64 边界（实测样本没有触发这种情况）。
- 所有间隙（含表尾到首文件）都是 0xFF，没有例外。
- CRC 字段本身参与 `size`，但计算时置零。

## 2. M1 验证结果

| 版本 | 条目数 | 块大小 | 从块重建 | 从解包目录重建 |
|---|---:|---:|---|---|
| v1_06 | 558 | 15,247,296 | ✅ byte-identical | — |
| v1_09 | 846 | 39,736,768 | ✅ byte-identical | ✅ byte-identical |
| v3_0_14 | 558 | 15,247,296 | ✅ byte-identical | — |

复现：

```bash
python3 scripts/roma_repack.py --check extracted/instrument/v1_09/update.bin
python3 scripts/roma_repack.py --from-dir extracted/instrument/v1_09/roma \
        --order extracted/instrument/v1_09/update.bin --out /tmp/roma.bin
```

> 「从块重建」证明排布规则正确；「从目录重建」额外证明 `roma_extract.py` 解出的
> 846 个文件与原块内容**逐字节一致**（无损往返）。

## 3. 端到端流程

`scripts/build_instrument.py`：

```
1. 读基线 update.bin（只读，不修改原文件）
2. 应用替换（--replace ROMA路径=新文件，可多次；或 --roma-dir 整目录）
3. 重打 ROMA：保持原条目顺序与新内容，按 64 对齐重算所有 offset 与块大小
4. 重组 update.bin：
   - 更新 UPDF 条目表里 ROMA 的 size
   - 更新 UPDF 头 +0x08 total_size
   - ROMA 是最后一个条目，其偏移不变（本工具会检查 ROMA 之后无内容）
5. 修 CRC：BANI → ROMA → UPDF（由内到外）
6. 写 instrument.zip（mcuapp.bin + update.bin）
7. 写 md5.txt（32 位大写，无文件名、无换行，与原包格式一致）
8. 自检：三处 CRC + total_size + zip 内文件与磁盘一致
```

每步都有硬校验：ROMA 之后若还有内容、目标路径不存在、路径超 64 字节，
都会直接报错退出，不会产出半成品。

## 4. 场景 A / B / C 实测

基线：v1_09（44,717,504 字节，ROMA 0x25E55C0 / 846 条）。

### 场景 A：同大小 PNG 替换

目标 `assets/default/raw/images/xx/LightNotOffCar_PositionFR.png`（228 B）
← `SubpageNum3_3_2.png`（228 B，内容不同）。

| 检查 | 结果 |
|---|---|
| ROMA 大小 | 0x25E55C0 → 0x25E55C0（+0） |
| 文件差异 | 1 个（目标），其余 845 个逐字节一致 ✅ |
| 三处 CRC | UPDF ✅ BANI ✅ ROMA ✅ |
| update.bin 总长 | 44,717,504 → 44,717,504 |

**PASS**

### 场景 B：不同大小 PNG 替换

目标同上（228 B）← `PWRbarN.png`（130 B）。

| 检查 | 结果 |
|---|---|
| ROMA 大小 | 0x25E55C0 → 0x25E5580（**-64**，因 64 对齐取整） |
| UPDF 条目 ROMA size | 0x25E5580 = 实际 ✅ |
| UPDF total_size | 0x2AA5580 = 文件实际长度 44,717,440 ✅ |
| 文件差异 | 1 个，其余 845 个一致 ✅ |
| 三处 CRC | 全部 OK ✅ |

**PASS**

> 注意：替换后 ROMA 只缩小了 64 字节而不是 98 字节，因为按 64 对齐取整。
> 这正是"必须按 64 而不是 32 算"的直观体现。

### 场景 C：改 UI 布局后替换

用 `awtk_bin2bin.py --set-layout "0/0/2" 111,222,333,444` 改 `home_window.bin`，
替换回 ROMA 后重新解包：

| 检查 | 结果 |
|---|---|
| 文件差异 | 1 个（`ui/home_window.bin`） |
| 三处 CRC | 全部 OK ✅ |
| 解包后布局 | `(111, 222, 333, 444)` ✅ |
| ROMA 大小 | 不变（改布局不改变长度） |

**PASS**

## 5. 工具用法

```bash
# 列出 ROMA 条目
python3 scripts/roma_repack.py --list update.bin

# 原样重建校验（M1）
python3 scripts/roma_repack.py --check update.bin

# 单文件替换（自动重排 offset、更新 UPDF、修 CRC）
python3 scripts/roma_repack.py --replace <ROMA内路径> --with new.png \
        --in update.bin --out update_new.bin

# 端到端出包
python3 scripts/build_instrument.py \
    --base extracted/instrument/v1_09/update.bin \
    --mcuapp extracted/instrument/v1_09/mcuapp.bin \
    --replace assets/default/raw/images/xx/xxx.png=/tmp/new.png \
    --out-dir /tmp/build
# -> /tmp/build/{update.bin, mcuapp.bin, instrument.zip, md5.txt}

# 全场景回归
python3 scripts/t14_e2e.py
```

## 6. 剩下的风险（都是"未上车"层面）

1. **未上车验证**。产出包内部自洽（三处 CRC + 结构 + md5），但车端是否接受
   取决于 OTA 层的额外约束（`targetVersion` 必须大于当前版本、`instrument_versions.txt`、
   `update_config.txt` 未改动）。本工具**不生成**这两个文件，需按原包拷贝并手改版本号。
2. **zip 压缩参数与原包不同**（我们用 `ZIP_DEFLATED` 默认参数），因此新
   `instrument.zip` 的 md5 必然不同——这没关系，`md5.txt` 是重新生成的。
   若车端校验的是 zip 内文件的 md5 而非 zip 自身，也未受影响（我们只改 update.bin）。
3. **不支持的改动**：BANI 块变大/变小（会移动 ROMA 偏移）。当前 `rewrap_updf`
   假设 ROMA 之后无内容、且只更新 ROMA 的 size；若要改 BANI 长度，需要同时
   更新 ROMA 的 offset 与条目表位置，属下一步工作。
4. **`--from-dir` 依赖 `--order`**：目录本身没有顺序信息，必须用原包条目顺序，
   否则重排虽然合法但会与原包不同。

## 7. 未完成

- BANI 变更导致 ROMA 偏移移动的重排（当前只支持 ROMA 内部变更）。
- 实车刷写验证。
- `instrument.zip` 内文件的存储方式（是否允许 deflate）未与原包比对；
  若车端要求 store 模式，改一行即可。
