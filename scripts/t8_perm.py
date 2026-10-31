#!/usr/bin/env python3
"""T8: 用内容锚点找出两个版本之间的"块级重排"关系。

做法：对 B 建 12 字节块(每 4 字节取一个)的哈希表 -> 偏移；对 A 的每 1KB 块取其开头锚点，
查它在 B 中的位置。输出 (A偏移 -> B偏移, 位移量)。若位移量呈若干个常数，说明是块重排。
"""
import sys
from collections import Counter

A = sys.argv[1]
B = sys.argv[2]
a = open(A, "rb").read()
b = open(B, "rb").read()
K = 12

idx = {}
for i in range(0, len(b) - K, 4):
    idx.setdefault(b[i:i + K], i)

rows = []
for o in range(0, len(a) - K, 0x400):
    hit = None
    for j in range(o, min(o + 0x40, len(a) - K), 4):
        p = idx.get(a[j:j + K])
        if p is not None:
            hit = (j, p - j)
            break
    rows.append((o, hit))

print(f"A={A} ({len(a)}) B={B} ({len(b)})")
print(f"锚点命中率: {sum(1 for _,h in rows if h)}/{len(rows)}")
deltas = Counter(h[1] for _, h in rows if h)
print("位移量 top10:", deltas.most_common(10))
print("\nA偏移 -> B偏移 (delta)，每行 4 个:")
line = []
for o, h in rows:
    if h:
        line.append(f"{o:06x}->{h[1]:+#x}")
    else:
        line.append(f"{o:06x}->?")
    if len(line) == 4:
        print("  " + "  ".join(line))
        line = []
if line:
    print("  " + "  ".join(line))
