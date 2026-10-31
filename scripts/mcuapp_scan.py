#!/usr/bin/env python3
"""T7: 逐块搜索单字节 XOR / ADD 变换的"代码相似度"，并给出分段图。

代码相似度 = 以 16-bit 半字的高字节直方图 c[h] 对权重表 w 做匹配：
对 XOR 密钥 k，score(k)=sum_h c[h]*w[h^k]；若某块的代码被单字节 XOR 加密，
该块在某个 k 上会显著凸起。ADD 同理 score(k)=sum_h c[h]*w[(h-k)&255]。

用法: python3 scripts/mcuapp_scan.py <file> [block]
"""
import math
import sys
from collections import Counter

# 典型 Thumb(16-bit) 指令"高字节"经验权重
W = [1] * 256
for h in range(256):
    v = 1.0
    if h in (0xB5, 0xBD, 0xB4, 0xBC):
        v = 10.0                      # push/pop
    elif h == 0x47:
        v = 5.0                       # bx/blx
    elif 0xF0 <= h <= 0xF7:
        v = 6.0                       # bl/b.w 前导
    elif 0xF8 <= h <= 0xFF:
        v = 2.0
    elif 0xD0 <= h <= 0xDF:
        v = 2.5                       # 条件跳转
    elif 0xE0 <= h <= 0xE7:
        v = 1.5                       # b
    elif 0x60 <= h <= 0x7F:
        v = 3.0                       # ldr/str imm
    elif 0x20 <= h <= 0x3F:
        v = 2.0                       # movs/cmp/adds imm
    elif 0x00 <= h <= 0x0F:
        v = 1.2
    elif 0x80 <= h <= 0x8F:
        v = 1.2
    W[h] = v


def block_scan(d, lo, hi):
    c = Counter(d[lo + 1:hi:2])          # 偶地址半字的高字节
    n = sum(c.values()) or 1
    base = sum(c[h] * W[h] for h in c) / n
    best_x = max(((sum(c[h] * W[h ^ k] for h in c) / n, k) for k in range(256)))
    best_a = max(((sum(c[h] * W[(h - k) & 255] for h in c) / n, k) for k in range(256)))
    return base, best_x, best_a, n


def main():
    path = sys.argv[1]
    bs = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x1000
    d = open(path, "rb").read()
    n = len(d)
    print(f"{path} size={n} block=0x{bs:x}")
    print("每块：base=原始得分, xor=最优XOR得分(key), add=最优ADD得分(key)")
    print(f"{'off':>8} {'base':>6} {'xor':>6} {'k':>4} {'add':>6} {'k':>4}")
    hot = []
    for off in range(0, n - bs + 1, bs):
        b, x, a, cnt = block_scan(d, off, off + bs)
        flag = ""
        if x[0] > 1.6 * b or a[0] > 1.6 * b:
            flag = "  <<<"
            hot.append((off, b, x, a))
        print(f"{off:8x} {b:6.2f} {x[0]:6.2f} {x[1]:4d} {a[0]:6.2f} {a[1]:4d}{flag}")
    print(f"\n凸起块数: {len(hot)}")
    for off, b, x, a in hot[:20]:
        print(f"  {off:06x} base={b:.2f} xor={x[0]:.2f}@0x{x[1]:02x} add={a[0]:.2f}@0x{a[1]:02x}")


if __name__ == "__main__":
    main()
