#!/usr/bin/env python3
"""T8: 字节流自相关（lag 1..2048），检测隐藏的"行宽/记录宽"。"""
import sys
from collections import Counter

d = open(sys.argv[1], "rb").read()
lo = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x2A0
hi = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x30000
a = d[lo:hi]
n = len(a)
base = Counter(a)


def eq_rate(lag):
    k = 0
    step = 1 if lag < 256 else max(1, lag // 64)
    tot = 0
    for i in range(0, n - lag, step):
        tot += 1
        if a[i] == a[i + lag]:
            k += 1
    return k / tot, tot


exp = sum((v / n) ** 2 for v in base.values())
print(f"0x{lo:x}-0x{hi:x} n={n} 随机期望相等率={exp:.4f}")
rows = []
for lag in list(range(1, 65)) + [96, 128, 160, 192, 224, 256, 320, 384, 512, 768, 1024, 1536, 2048]:
    r, t = eq_rate(lag)
    rows.append((r, lag, t))
rows.sort(reverse=True)
print(f"{'lag':>6} {'相等率':>8} {'样本':>8}")
for r, lag, t in rows[:12]:
    print(f"{lag:6d} {r:8.4f} {t:8d}")
