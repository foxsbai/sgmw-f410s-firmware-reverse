#!/usr/bin/env python3
"""T8: 找 v1_06 / v1_09 之间的最长逐字节相同段（相同偏移，不做对齐）。"""
import sys

a = open(sys.argv[1], "rb").read()
b = open(sys.argv[2], "rb").read()
n = min(len(a), len(b))
runs, i = [], 0
while i < n:
    if a[i] == b[i]:
        j = i
        while j < n and a[j] == b[j]:
            j += 1
        if j - i >= 128:
            runs.append((i, j - i))
        i = j
    else:
        i += 1
runs.sort(key=lambda t: -t[1])
print(f"同偏移相同段 >=128B: {len(runs)} 段, 合计 {sum(l for _, l in runs)} B")
for o, l in runs[:15]:
    print(f"  0x{o:06x} len={l}")
