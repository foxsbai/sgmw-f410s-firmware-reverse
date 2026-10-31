# T9: UPDF / ROMA 头校验算法 —— 已解出

> 对象：`extracted/instrument/{v1_06,v1_09,v3_0_14}/update.bin`
> 工具：`scripts/updf_checksum.py`、`scripts/t9_map.py`、`scripts/t9_xref.py`、`scripts/t9_dis.py`
> 原始输出：`docs/analysis/logs/T9-map.txt`、`T9-xref.txt`、`T9-dis-hash.txt`、
> `T9-dis-checksumfail.txt`、`T9-dis-crcerr.txt`
> **状态：两个字段全部解出，4/4 实测值 PASS，另有第三份包 v3_0_14 交叉验证通过。**

## 结论（先看这里）

**UPDF 头 +0x0C 与 ROMA 头 +0x0C 是同一个算法：CRC-32/MPEG-2。**

| 参数 | 值 |
|---|---|
| 多项式 poly | `0x04C11DB7`（**非反射 / MSB-first**，即 CRC-32/MPEG-2 的 poly） |
| 初值 init | `0xFFFFFFFF` |
| 输出异或 xorout | `0x00000000`（**不做最终取反**） |
| refin / refout | false / false |
| 查表法 | 256 × u32 表，表基址 = 固件 vaddr `0x2023D818` |

| 字段 | 校验域 | 特殊处理 |
|---|---|---|
| UPDF `+0x0C` | **整个 update.bin 文件**（从 0x00 到文件末尾，含 0xFF 填充、BANI、ROMA） | 先把自己 4 字节 `+0x0C..+0x0F` 置 0 |
| ROMA `+0x0C` | **整个 ROMA 块**（`ROMA_offset` 起，长度 = ROMA 头 `+0x08`） | 先把自己 4 字节 `+0x0C..+0x0F` 置 0 |

注意两者是**嵌套**的：ROMA 块位于整个文件内，所以改 ROMA 内任何字节都要
「先修 ROMA 头 → 再修 UPDF 头」，顺序反了 UPDF 必失配。`--fix` 已按此顺序实现。

## 1. 四值验证结果（T9 验收判据）

```
文件        字段              期望          计算  结果
v1_06     UPDF      4b987670    4b987670  PASS
v1_06     ROMA      e240abfd    e240abfd  PASS
v1_09     UPDF       9d1b4bd     9d1b4bd  PASS
v1_09     ROMA      9e722851    9e722851  PASS

合计 4/4 PASS
```

补充交叉验证：`v3_0_14/update.bin`（20228032 B，与 v1_06 同一镜像）
→ UPDF `0x4B987670`、ROMA `0xE240ABFD`，同样 PASS。

复现命令：

```bash
python3 scripts/updf_checksum.py extracted/instrument/v1_06/update.bin --all
python3 scripts/updf_checksum.py extracted/instrument/v1_09/update.bin --all
python3 scripts/updf_checksum.py --selftest      # CRC-32/MPEG-2 标准自检向量
```

自检向量：`CRC-32/MPEG-2("123456789") = 0x0376E6E7`，快慢两种实现一致。

**为什么 T1 没试出来**：T1 试的是 zlib 的 CRC-32（`0xEDB88320`，反射，
xorout=`0xFFFFFFFF`）。本算法是**非反射**且**不取反**，数值完全不同，
不是"起始偏移/置零"的问题，而是多项式方向 + 输出约定都不同。

## 2. 固件侧证据

主固件块（文件 `0x40000` 起，大小取 UPDF 头 `+0x20`）是明文 ARM（A32）代码。
基址换算（实测确认）：**块内偏移 r ↔ vaddr `0x20000000 + r` ↔ 文件 `0x40000 + r`**。

### 2.1 CRC 函数

| 项 | 地址 |
|---|---|
| CRC 函数 | vaddr `0x200B4228` / 文件 `0xCB228` |
| 多项式表 | vaddr `0x2023D818` / 文件 `0x27D818`（1024 B） |

反汇编（`logs/T9-dis-hash.txt`）：

```
200b4228: movs  r3, r2            ; crc = init（调用方传 0xFFFFFFFF）
200b422c: b     check
loop:
200b4230: ldr   r2, [pc, #0x2c]   ; -> 0x2023D818 表基址
200b4234: ldrb  ip, [r0]          ; 取一个字节
200b4238: eors  ip, ip, r3, lsr #24
200b423c: lsls  ip, ip, #2
200b4240: ldr   r2, [r2, ip]      ; table[idx]
200b4244: eors  r3, r2, r3, lsl #8
200b4248: adds  r0, r0, #1
check:
200b424c: movs  r2, r1
200b4250: subs  r1, r2, #1
200b4254: cmp   r2, #0
200b4258: bne   loop
200b425c: movs  r0, r3            ; 直接返回，无最终取反
200b4260: bx    lr
```

关键三点，逐条对应算法参数：

1. `eors ip, ip, r3, lsr #24` + `eors r3, r2, r3, lsl #8` → **MSB-first**（非反射）。
2. 表首项实测：`table[0]=0x00000000, table[1]=0x04C11DB7` → 与 poly 0x04C11DB7 的
   非反射表逐项一致（已用 256 项全比对验证）。
3. 函数内**没有** `mvn`/`eor #0xFFFFFFFF`，调用方传 `mvn r2, #0` 即 init=0xFFFFFFFF，
   结果直接返回 → **xorout = 0**。

调用点共 19 处（`scripts/t9_xref.py` 的同类扫描）。其中 `0x2017FA70` 是
"计算 → 与已存值 cmp → 不等跳错"的典型校验路径：

```
2017fa5c: mvn   r2, #0                     ; init = 0xFFFFFFFF
2017fa60: subs  r1, fp, r5                 ; len
2017fa70: bl    0x200b4228                 ; crc(buf, len, init)
2017fa74: cmp   r8, r0                     ; r8 = 存储值
2017fa78: bne   0x2017fbc8                 ; -> 打印 "Bad CRC"（0x20285484）
```

`logs/T9-dis-checksumfail.txt` 里 `0x2008AE74..0x2008AF08` 还有另一处：
`mvn r2,#0` + `mov r1,#0x100` + `str sl,[r0,#0xc]` —— 对 0x100 字节头做
CRC 后写回 `+0x0C`，与本算法"字段在 +0x0C、计算前先清 0"的用法一致。

### 2.2 定位过程（可复用）

1. **代码/数据测绘**（`t9_map.py`）：4 KB 窗口线性反汇编，覆盖率 >90% 判为 CODE。
   全文 653 个窗口中 121 个完全可解码；字符串区 `0x230000..0x28D000` 为 DATA。
2. **字符串定位**：`checksum fail, don't update` = 块内 `0x26E050`；
   `This mcuapp.bin checksum error` = `0x26AFB0`；`Bad CRC` = `0x285484`；
   `CRC Error %x!=%x` = `0x26E2B0`。
3. **交叉引用**（`t9_xref.py`）：扫 `LDR Rd,[pc,#imm]` / `ADD|SUB Rd,pc,#imm` /
   `MOVW+MOVT`，把字面量池的值与字符串 vaddr 比对。
   注意：**屏蔽 Rd 位（bit15–12）**，掩码 `0x0FFF0000`；早期用 `0xFFFFF000`
   只匹配 Rd=r0，会漏掉 `ldr r3,[pc,#0x6f8]` 这类引用（"Bad CRC" 就是这样漏掉的）。
4. 顺着引用点回到函数，找到 `bl 0x200b4228`，读循环体识别出 CRC 结构。

> 记录一个已排除的错误假设：T3 曾称"基址 0x20000000、file offset == vaddr − 0x20000000"。
> 实际是 **`vaddr = 0x20000000 + 块内偏移`**，即 `file = vaddr − 0x20000000 + 0x40000`。
> 用错基址会让所有字符串指针差 0x40000，扫描结果全空。

## 3. 校验域是怎么确定的

先用 v1_06 穷举候选区间与参数组合（init ∈ {0, 0xFFFFFFFF}，xorout ∈ {0, 0xFFFFFFFF}），
在「整文件 + 字段置零」上第一次命中，再拿 v1_09 独立复现（两文件大小不同、
ROMA 大小不同），最后由 v3_0_14 三度确认。三份包里含两个不同镜像内容、
两个不同 ROMA 尺寸，不存在"碰巧"的可能。

排除过的相邻假设（都不成立）：

| 假设 | v1_06 计算值 |
|---|---|
| 整文件不置零 | `0x35A47619`（ROMA 同） |
| 从 `+0x10` 起算 | `0x06823608` |
| 从 `+0x24` 起算（跳过校验字段与 hw_string） | `0xFAF1048A` |
| 只算头部 `0..0x3C` / `0..0x24` | 不匹配 |
| 只算主固件块 `0x40000..` | 不匹配 |

唯一命中：**整文件（或整 ROMA 块）+ 字段置零 + init 0xFFFFFFFF + xorout 0**。

## 4. 工具 `scripts/updf_checksum.py`

```bash
python3 scripts/updf_checksum.py <update.bin>            # UPDF 头校验（含 OK/MISMATCH）
python3 scripts/updf_checksum.py <update.bin> --roma     # 加算 ROMA 头校验
python3 scripts/updf_checksum.py <update.bin> --fix      # 全部重算，写 <name>.fixed.bin
python3 scripts/updf_checksum.py <update.bin> --fix -o out.bin
python3 scripts/updf_checksum.py --selftest              # CRC 自检向量
```

实现要点：

- 大文件性能：用 `zlib.crc32`（反射实现）配合"每字节位反转表 `bytes.translate`"
  与整体 32 位位反转，等价于逐字节 MSB 算法。44 MB 文件约 0.2 s；
  同时保留纯 Python 参考实现 `crc32_mpeg2_slow()` 用于对拍。
- `--fix` 顺序：**先 ROMA、后 UPDF**（UPDF 覆盖 ROMA，顺序反了会失配）。
- `--fix` 写出新文件后会自动复核两个字段并打印 OK/FAIL。

端到端测试（在副本上做）：把 v1_06 的 `0x600000` 改 1 字节后

```
UPDF 0x0C: 0x4B987670 -> 0xFCBD08A4
ROMA 0x0C: 0xE240ABFD -> 0x0A55217D (offset 0x4C0000)
复核 UPDF: OK    复核 ROMA: OK
与原始文件不同字节数: 9   （1 个改动字节 + 4 个 ROMA 字段 + 4 个 UPDF 字段）
```

## 5. 对换肤的意义与剩余风险

- **阻塞点解除**：ROMA 块内任意资源改动后，按上述规则重算两个字段即可保证
  头部校验自洽。`scripts/updf_checksum.py --fix` 已可直接用于产出新包。
- **仍未证明的**：车端是否**真的**校验这两个字段、以及是否还有别处校验
  （例如 SoC 侧 OTA 层或 bootloader）。本任务只证明了"算法与现有包完全吻合"，
  没有做上车验证。`[未验证]`
- **BANI 块**（`+0x24`）另有校验字段，公式未解（U-02），改 BANI 仍然不行。
  本次未展开。
- `docs/UPDF-FORMAT.md` 与 `docs/UNKNOWNS.md` 里 U-01/U-03 仍写着"未解"，
  下一轮需同步更正（本轮按任务约束未改动其它文档）。

## 6. 脚本与日志索引

| 文件 | 用途 |
|---|---|
| `scripts/updf_checksum.py` | 校验计算 / 修正（交付工具） |
| `scripts/t9_map.py` | 主固件块 4 KB 窗口代码/数据测绘 |
| `scripts/t9_xref.py` | 位置无关寻址 → 字符串区交叉引用 |
| `scripts/t9_dis.py` | 指定区间反汇编（可自动回溯函数序言） |
| `docs/analysis/logs/T9-map.txt` | 653 个窗口的详细测绘表 |
| `docs/analysis/logs/T9-xref.txt` | ADR/LDR-PC/MOVW-MOVT 命中明细 |
| `docs/analysis/logs/T9-dis-hash.txt` | CRC 函数反汇编 |
| `docs/analysis/logs/T9-dis-checksumfail.txt` | "checksum fail" 相关函数 |
| `docs/analysis/logs/T9-dis-crcerr.txt` | "CRC Error %x!=%x" 相关函数 |
