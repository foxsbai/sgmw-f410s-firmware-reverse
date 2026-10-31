#!/usr/bin/env python3
"""T7: 测绘 mcuapp.bin 的明文/密文分布。

按固定块长统计：熵、可打印比、b5xx(Thumb push{lr}) 率、70 47(bx lr) 数、
00 00 占比、常见 Cortex-M 序言字节率。按块分类后合并成连续区间输出。

用法: python3 scripts/mcuapp_map.py <mcuapp.bin> [block_size]
"""
import math
import sys
from collections import Counter

BS = 256

# 典型 Cortex-M 函数序言/收尾字节对（非 4 字节对齐，全位置统计）
PROLOG = [b"\xb5", b"\x2d\xe9", b"\x70\x47", b"\x00\xb5", b"\x10\xb5"]


def ent(b):
    if not b:
        return 0.0
    c = Counter(b)
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c.values())


def stats(b):
    n = len(b)
    if n == 0:
        return {}
    pr = sum(1 for x in b if 32 <= x < 127 or x in (9, 10, 13)) / n
    b5 = b.count(0xB5) / n
    bx = len(b)  # placeholder
    bxcount = sum(1 for i in range(n - 1) if b[i] == 0x70 and b[i + 1] == 0x47)
    z = b.count(0) / n
    ff = b.count(0xFF) / n
    return {"ent": ent(b), "pr": pr, "b5": b5, "bx": bxcount, "z": z, "ff": ff}


def classify(s):
    if s["z"] > 0.5 or s["ff"] > 0.5:
        return "PAD"
    if s["pr"] > 0.72:
        return "TEXT"
    if s["ent"] > 7.5:
        return "OPAQUE"
    if s["b5"] > 0.02 or (s["ent"] < 6.8 and s["pr"] < 0.55 and s["b5"] > 0.008):
        return "CODE"
    return "DATA"


def main():
    path = sys.argv[1]
    bs = int(sys.argv[2]) if len(sys.argv) > 2 else BS
    d = open(path, "rb").read()
    n = len(d)
    print(f"file={path} size={n} (0x{n:x}) block={bs}")

    blocks = []
    for off in range(0, n, bs):
        b = d[off:off + bs]
        s = stats(b)
        blocks.append((off, len(b), s, classify(s)))

    # 连续同类合并
    runs = []
    for off, ln, s, c in blocks:
        if runs and runs[-1][2] == c:
            r = runs[-1]
            r[1] = off + ln
            r[3].append(s)
        else:
            runs.append([off, off + ln, c, [s]])

    print("\n== 区间表 ==")
    print(f"{'start':>8} {'end':>8} {'len':>7} {'class':<6} {'ent':>5} {'print':>6} {'b5%':>6} {'bx':>5} {'zero%':>6}")
    for a, b, c, ss in runs:
        m = lambda k: sum(x[k] for x in ss) / len(ss)
        print(f"{a:8x} {b:8x} {b-a:7d} {c:<6} {m('ent'):5.2f} {m('pr'):6.3f}"
              f" {m('b5')*100:6.2f} {sum(x['bx'] for x in ss):5d} {m('z')*100:6.1f}")

    print("\n== 分布图（每字符 = 1 块: C=CODE T=TEXT O=OPAQUE D=DATA P=PAD, 64/行）==")
    line = []
    for i, (off, ln, s, c) in enumerate(blocks):
        line.append({"CODE": "C", "TEXT": "T", "OPAQUE": "O", "DATA": "D", "PAD": "P"}[c])
        if len(line) == 64:
            print(f"{blocks[i-len(line)+1][0]:06x} " + "".join(line))
            line = []
    if line:
        print(f"{blocks[len(blocks)-len(line)][0]:06x} " + "".join(line))

    # 头部 dword 表（前 0x100）
    print("\n== 头部 0x00..0x100 作为 dword ==")
    for i in range(0, min(0x100, n), 16):
        ws = [int.from_bytes(d[i + j:i + j + 4], "little") for j in range(0, 16, 4)]
        print(f"{i:04x}: " + " ".join(f"{w:08x}" for w in ws))

    # 全局 b5/bx 统计
    tot_b5 = d.count(0xB5)
    tot_bx = sum(1 for i in range(n - 1) if d[i] == 0x70 and d[i + 1] == 0x47)
    print(f"\n全局: b5={tot_b5} ({tot_b5/n*100:.2f}%)  '70 47'={tot_bx}")


if __name__ == "__main__":
    main()
