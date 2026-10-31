# T22: mcuapp.bin 的 front/back 子镜像结构

> 对象：`extracted/instrument/{v1_06,v1_09}/mcuapp.bin`
> 工具：`scripts/t9_xref.py` 同法（字面量池 → LDR → 函数）、`scripts/t9_dis.py`
> 反汇编全文：`docs/analysis/logs/T22-dis-mcufileinfo.txt`
> **状态：结构完全解出，CRC 双版本 PASS；U-06 不受影响，U-07 得到解释。**

## 结论

**`mcuapp.bin` 不是半个镜像，而是一个自带 front + back 的完整容器。**

```
0x00000 .. 0x00200    front   （512 B：Cortex-M 向量表 + 两个指针）
0x00200 .. 0x00210    头部 16 B：{backfilesize, backfilecrc, frontfilesize(=0x208), frontfilecrc}
0x00210 .. EOF        back    （= 文件剩余全部）
```

- **校验算法 = 标准 CRC-32（反射 / IEEE，即 zlib）**，不是 T9 那个 MPEG-2。
- `frontfilecrc` = CRC-32(`file[0:0x208]`)；`backfilecrc` = CRC-32(`file[0x210:]`)；
  `backfilesize` = `filesize − 0x210`。
- 两版本全部 **PASS**（见 §3）。
- **U-06 不受影响**：back 占文件 99.8%，就是 T8 分析过的那批字节，front/back 切分
  不改变"代码不可解码"这一事实。
- **U-07 得到解释**：文件按自身格式是**完整**的（CRC 自洽），不存在"尾部被截断"；
  `0x34FE8` 超出文件尾是因为它是**flash 绝对地址**，需要减去加载基址。

## 1. 字符串定位与引用回溯

日志字符串（T7 给的偏移为文件偏移，块内 = 文件 − 0x40000）：

| 字符串 | 块内偏移 | vaddr |
|---|---:|---:|
| `mcuappfileinfo.frontfilesize = 0x%x` | 0x266FBC | 0x20266FBC |
| `mcuappfileinfo.backfilesize = 0x%x` | 0x26AF44 | 0x2026AF44 |
| `mcuappfileinfo.frontfilecrc = 0x%x` | 0x26AF8C | 0x2026AF8C |
| `mcuappfileinfo.backfilecrc = 0x%x` | 0x26AF68 | 0x2026AF68 |
| `calc_frontfilecrc = 0x%x` | 0x271FD0 | 0x20271FD0 |
| `calc_backfilecrc = 0x%x` | 0x271FEC | 0x20271FEC |
| `/usb/mcuapp.bin` | 0x281990 | 0x20281990 |
| `Open mcuapp.bin fail.` | 0x2770A0 | 0x202770A0 |

用 T9 的方法（字面量池 → `LDR Rd,[pc,#imm]` → 回溯 `push {…,lr}`）：

- 四条 `mcuappfileinfo.*` 的引用全部落在 **vaddr `0x2006A180`** 开头的函数里；
- 该函数的调用者是 vaddr `0x2006A548` 的 **USB 升级入口**，其中
  `0x6A87C: ldr r7, [pc,#0xd50]` 取出字符串 **`/usb/mcuapp.bin`**，随后 `bl 0x2006a180`。

## 2. 文件布局（由反汇编推出，并用 CRC 证实）

`0x2006A180` 的关键指令：

```
6a20c: mov  r1, #0x200      ; 128 ROR 30 = 0x200
6a214: bl   fseek(f, 0x200, SEEK_SET)
6a228: bl   fread(sp, 1, 16, f)          ; 读 16 字节头部
6a234..6a260: 依次打印
  [sp+0x00] → "backfilesize"
  [sp+0x04] → "backfilecrc"
  [sp+0x08] → "frontfilesize"
  [sp+0x0c] → "frontfilecrc"
6a264: ldr r0,[sp,#8]; cmp r0,#0x208; bne 错误   ; 强制 frontfilesize == 0x208
6a288: fseek(f, 0, SEEK_SET)
6a2ac: fread(sp+0x1c, 1, 0x208, f)       ; front = 文件前 0x208 字节
       → CRC → "calc_frontfilecrc"，与 [sp+0x0c] 比较
6a384: fseek(f, 0x210, SEEK_SET)         ; back 起点 = 0x210
       → 分块 CRC → "calc_backfilecrc"，与 [sp+0x04] 比较
6a350: backfilesize == filesize − 0x210  （r7 = ~0xF & ~0x200 = −0x210）
```

实测头部（v1_09，`0x200..0x210`）：

```
70 31 03 00 | 90 69 f3 37 | 08 02 00 00 | a6 ca e0 10
backsize     backcrc        frontsize     frontcrc
0x33170      0x37F36990     0x208         0x10E0CAA6
```

`0x33170 + 0x210 = 0x33380` = 文件大小 ✓。

### front 区里有什么

| 偏移 | 内容 |
|---|---|
| `0x000–0x100` | Cortex-M 向量表（SP=`0x10010000`、Reset=`0x1A5A8`，非零字节 54 个） |
| `0x100–0x200` | 几乎全 0，只有 6 个非零字节：`0x1058C`(@0x100) 与 `0x10C54`(@0x124) 两个 32 位值 |

### 注意：front 的 CRC 覆盖 [0, 0x208)

即包含头部前 8 字节（backsize/backcrc），但不包含 frontsize/frontcrc 自身。
这是实测 CRC 通过验证的结论，不是推测。

## 3. 校验算法与验证

`0x2008A538 / 0x2008A554 / 0x2008A574` 是一组 CRC 辅助函数：

```
8a4a4: 建 256 项表（反射位算法，多项式取自 0x8a58c = 0x04C11DB7）
8a544: mvn r0,#0 → 0xFFFFFFFF 作为初值
8a520: crc = table[(crc ^ byte) & 0xFF] ^ (crc >> 8)
8a57c: mvn r1,#0; eors r0,r1,r0   → 最终取反
```

即 **CRC-32/IEEE（zlib 同款）**：poly `0xEDB88320`（= `0x04C11DB7` 反射）、
init `0xFFFFFFFF`、xorout `0xFFFFFFFF`。**与 T9 的 MPEG-2 不是同一个算法**。

验证（`zlib.crc32`）：

| 版本 | front 长度 | 计算 | 存储 | 结果 | back 长度 | 计算 | 存储 | 结果 |
|---|---:|---|---|---|---:|---|---|---|
| v1_06 | 520 | `0xCAFBF264` | `0xCAFBF264` | **PASS** | 209,600 | `0x1C677137` | `0x1C677137` | **PASS** |
| v1_09 | 520 | `0x10E0CAA6` | `0x10E0CAA6` | **PASS** | 209,264 | `0x37F36990` | `0x37F36990` | **PASS** |

## 4. 切分与反汇编验证

按上面的边界切分后：

- `front = mcuapp.bin[0:0x200]`（512 B，向量表 + 两个指针）
- `back  = mcuapp.bin[0x210:]`（209 KB）

back 的开头是 ASCII：`"8450555 %..."`，紧接着就是 T3/T7 见过的身份串
`410S00600HA0240003F411S--SBH--2713967…`（在文件 0x22A 处，正好落在 back 内）。

**反汇编仍然不可行**：

| 起点 | 模式 | 结果 |
|---|---|---|
| back 起点 `0x210` | Thumb | 乱码（`adds r4,#0x38…`） |
| 复位入口 `0x1A5A8`（基址 0） | Thumb | 乱码 |
| 同上，基址 0x4000 / 0x8000 / 0x10000 换算后 | Thumb | 乱码（`strh/ldrb` 反复） |

这与 T8 的结论一致：**编码与位置无关，切分不改变可解码性**。

## 5. 对 U-06 / U-07 的结论

### U-06（代码区编码）

**不受影响。** front 只有 512 B，back 是 T8 已经统计过的同一批字节
（H1=4.49、`bx lr` 只有 3 个）。front/back 切分解释了**文件组织**，
但没有解释**为什么字节不可执行**。U-06 维持原判定：
既非压缩也非加密，剩余可能是"内容相关的带状态重映射"。

### U-07（v1_06 复位入口 0x34FE8 超出文件尾）

**不是文件被截断。** 两条证据：

1. front/back 的 CRC 全部自洽（§3），`backfilesize` 恰好等于 `filesize − 0x210`，
   说明文件按自身格式是完整的；
2. 向量表的 Reset 是 **flash 绝对地址**，不是文件偏移。文件里没有任何字段声明加载基址。

若加载基址为 **0x10000**，两版的全部向量都落在文件内：

| 版本 | 向量值 | −0x10000 = 文件偏移 | 是否在文件内（<0x334D0 / <0x33380） |
|---|---|---|---|
| v1_06 | `0x34FE8` | `0x24FE8` | ✅ |
| v1_06 | `0x3D5D4` / `0x3D5D8` / `0x3D5DC` | `0x2D5D4` … | ✅（最大 0x2D5DC） |
| v1_09 | `0x1A5A8` | `0xA5A8` | ✅ |
| v1_09 | `0x10260`–`0x10266` | `0x260`–`0x266` | ✅ |

对照：同厂商的整车 MCU `fsl_app.s19` 向量表也放在 **0x8000**（应用区起点），
说明这家固件习惯把应用放在非 0 基址。`[推测]`：本文件基址 ≤ 0x10000 量级，
0x10000 是能让**所有**向量同时成立的取值。

**结论**：`0x34FE8` 超出文件尾 = 链接基址问题，不是尾部截断。
精确基址仍需实车/链接脚本确认，但 U-07 的"是否存在截断"已可回答：**不存在**。

## 未确定

1. **加载基址**：0x10000 是拟合所有向量的取值，但没有直接证据（无链接脚本、无 flash 分区表）。
2. front 区 `+0x100` 与 `+0x124` 两个指针（`0x1058C`、`0x10C54`）的用途未知。
3. 显示 MCU 的 flash 布局（bootloader 占多少）未知。
4. 未实车验证。

## 复现

```bash
# 读取头部并校验
python3 - <<'EOF'
import struct, zlib
d = open('extracted/instrument/v1_09/mcuapp.bin','rb').read()
backsize, backcrc, frontsize, frontcrc = struct.unpack_from('<4I', d, 0x200)
print(hex(backsize), hex(backcrc), hex(frontsize), hex(frontcrc))
print('front', zlib.crc32(d[:0x208]) & 0xffffffff == frontcrc)
print('back ', zlib.crc32(d[0x210:]) & 0xffffffff == backcrc)
EOF
```
