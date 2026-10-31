#!/usr/bin/env python3
"""T8: 对代码区试一批"改变字节直方图"的可逆变换，用 Thumb 判别器打分。

T7 已排除的信息：任何**逐字节双射**（XOR/ADD 固定值、S-box、nibble swap、bit 反转）
必然保持字节多重集不变，因此 b5 计数恒为 65 —— 全部不成立。
能改变直方图的变换只有：跨字节的位运算、差分、压缩、位置相关密钥。
本脚本测其中的廉价项：
  shift-k   : out[i] = (c[i]<<k | c[i+1]>>(8-k)) & 0xff   （整条码流左移 k 位）
  rshift-k  : 右移版本（等价于左移 8-k 后再跨字节）
  xor-delta : out[i] = c[i] ^ c[i-1]（解差分）
  add-delta : out[i] = c[i] - c[i-1]
  xor-delta2: out[i] = c[i] ^ c[i-2]
  bitrev-nib: 反转每个字节并交换半字节
评分：b5 率、70 47 数、BL 对数（半字1高位 F0-F7 且半字2高位 F8-FF）。
用法: python3 scripts/t8_transforms.py <file> [lo] [hi]
"""
import sys


def score(d, lo, hi):
    seg = d[lo:hi]
    n = len(seg)
    b5 = seg.count(0xB5)
    lr = sum(1 for i in range(n - 1) if seg[i] == 0x70 and seg[i + 1] == 0x47)
    bl = 0
    base = lo & ~1
    for i in range(base, hi - 3, 2):
        h1 = d[i + 1]
        h2 = d[i + 3]
        if 0xF0 <= h1 <= 0xF7 and 0xF8 <= h2 <= 0xFF:
            bl += 1
    return b5 / max(n, 1) * 100, lr, bl


def shift(d, k):
    out = bytearray(len(d))
    for i in range(len(d) - 1):
        out[i] = ((d[i] << k) | (d[i + 1] >> (8 - k))) & 0xFF
    return bytes(out)


def main():
    path = sys.argv[1]
    d = open(path, "rb").read()
    lo = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x2A0
    hi = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x30000
    print(f"{path} range 0x{lo:x}-0x{hi:x} ({hi-lo} B)")
    print(f"{'variant':>12} {'b5%':>7} {'bx_lr':>7} {'bl':>7}")

    variants = [("identity", d)]
    for k in range(1, 8):
        variants.append((f"shift{k}", shift(d, k)))
    # 差分
    xor1 = bytearray(d)
    for i in range(len(d) - 1, 0, -1):
        xor1[i] = d[i] ^ d[i - 1]
    variants.append(("xor-delta", bytes(xor1)))
    add1 = bytearray(d)
    for i in range(len(d) - 1, 0, -1):
        add1[i] = (d[i] - d[i - 1]) & 0xFF
    variants.append(("add-delta", bytes(add1)))
    xor2 = bytearray(d)
    for i in range(len(d) - 1, 1, -1):
        xor2[i] = d[i] ^ d[i - 2]
    variants.append(("xor-delta2", bytes(xor2)))
    # 每字节 bit 反转 + nibble swap
    br = bytes(int(f"{x:08b}"[::-1], 2) for x in d)
    variants.append(("bitrev", br))
    ns = bytes(((x & 0xF) << 4) | (x >> 4) for x in d)
    variants.append(("nibswap", ns))
    b5, lr, bl = score(d, lo, hi)
    print(f"{'identity':>12} {b5:7.2f} {lr:7d} {bl:7d}   <- 基线")
    for name, v in variants[1:]:
        a, b, c = score(v, lo, hi)
        print(f"{name:>12} {a:7.2f} {b:7d} {c:7d}")


if __name__ == "__main__":
    main()
