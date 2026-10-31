#!/usr/bin/env python3
"""T7 probe: 字节直方图 + 关键区域 hexdump。

用法: python3 scripts/mcuapp_probe.py <mcuapp.bin> [off:len ...]
"""
import sys
from collections import Counter

DEFAULT = ["0x1a5a8:0x80", "0x10260:0x40", "0xdb0:0x80", "0x200:0x80", "0x1bc00:0x40"]


def dump(d, off, ln, out):
    for i in range(off, min(off + ln, len(d)), 16):
        b = d[i:i + 16]
        hx = " ".join(f"{x:02x}" for x in b)
        asc = "".join(chr(x) if 32 <= x < 127 else "." for x in b)
        out.append(f"{i:06x}  {hx:<47}  {asc}")


def main():
    path = sys.argv[1]
    reqs = sys.argv[2:] or DEFAULT
    d = open(path, "rb").read()
    out = []

    out.append(f"size={len(d)} (0x{len(d):x})")
    c = Counter(d)
    out.append("\n== 全文件字节直方图 top32 ==")
    for v, n in c.most_common(32):
        out.append(f"  {v:02x} {n:7d} {n/len(d)*100:5.2f}%")
    out.append(f"  不同字节值数={len(c)}")
    nib_hi = Counter(x >> 4 for x in d)
    nib_lo = Counter(x & 0xF for x in d)
    out.append("  高 nibble: " + " ".join(f"{k:x}:{nib_hi[k]/len(d)*100:.1f}%" for k in range(16)))
    out.append("  低 nibble: " + " ".join(f"{k:x}:{nib_lo[k]/len(d)*100:.1f}%" for k in range(16)))

    # 16 字节块重复
    reps = Counter(d[i:i + 16] for i in range(0, len(d) - 15, 16))
    dup = [(v, n) for v, n in reps.most_common(8) if n > 1]
    out.append(f"\n== 重复的 16B 块 (前 8) ==")
    for v, n in dup:
        out.append(f"  x{n:4d}  {v.hex()}")

    for r in reqs:
        a, _, l = r.partition(":")
        off, ln = int(a, 0), int(l, 0)
        out.append(f"\n== dump 0x{off:x} +0x{ln:x} ==")
        dump(d, off, ln, out)

    txt = "\n".join(out)
    open("docs/analysis/logs/T7-probe.txt", "w").write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
