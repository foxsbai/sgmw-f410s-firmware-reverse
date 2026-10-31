#!/usr/bin/env python3
"""T8: 用 H(byte | pos mod P) 找记录周期 P=1..512。若存在记录结构，会出现明显下降。"""
import math
import sys

d = open(sys.argv[1], "rb").read()
lo = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x2A0
hi = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x30000
seg = d[lo:hi]

def h(counts, n):
    return -sum(v / n * math.log2(v / n) for v in counts if v)

def cond_entropy(p):
    classes = [[0] * 256 for _ in range(p)]
    for i, x in enumerate(seg):
        classes[i % p][x] += 1
    tot = 0.0
    for c in classes:
        n = sum(c)
        if n:
            tot += n / len(seg) * h(c, n)
    return tot

base = h([seg.count(v) for v in range(256)], len(seg))
print(f"{sys.argv[1]} 0x{lo:x}-0x{hi:x}  H0={base:.3f}")
print(f"{'P':>4} {'H(byte|pos%P)':>14} {'下降':>7}")
res = []
for p in list(range(1, 65)) + [96, 128, 160, 192, 224, 256, 320, 384, 448, 512]:
    v = cond_entropy(p)
    res.append((v, p))
best = sorted(res)[:15]
for v, p in best:
    print(f"{p:>4} {v:14.3f} {base-v:7.3f}")
