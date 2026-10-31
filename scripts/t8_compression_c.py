#!/usr/bin/env python3
"""T8/compression C: LZ match 结构 / 稀疏镜像假设 / 明文指针密度对比。

测试项：
 1. 局部重复率：4/8 字节 gram 在 32KB 窗口内是否重复（TARGET vs REF vs DEFLATE(REF) vs RANDOM）
 2. LZ 距离分布（命中时的距离分桶）
 3. 稀疏镜像假设：(addr,len) 记录扫描 + 固定 stride 结构
 4. 明文地址密度（per 4KB），TARGET vs REF vs DEFLATE(REF)
 5. 区内 ASCII 岛的位置与上下文熵（压缩流不可能保留逐字节 ASCII）
用法: python3 -I scripts/t8_compression_c.py <mcuapp.bin> <fsl_app.bin>
"""
import sys
import math
import zlib
import random
from collections import Counter


def h0(d):
    n = len(d)
    if not n:
        return 0.0
    return -sum(v / n * math.log2(v / n) for v in Counter(d).values())


def h1(d):
    n = len(d) - 1
    if n <= 0:
        return 0.0
    c = Counter(zip(d, d[1:]))
    c1 = Counter(d[:-1])
    return -sum(v / n * math.log2(v / c1[a]) for (a, b), v in c.items())


def match_stats(name, d, g, window=32768):
    last = {}
    hit = 0
    tot = 0
    dist = Counter()
    for i in range(len(d) - g + 1):
        k = d[i:i + g]
        p = last.get(k)
        if p is not None:
            dd = i - p
            if dd <= window:
                hit += 1
                dist[dd.bit_length()] += 1
        last[k] = i
        tot += 1
    print(f"[lz{g}] {name:<24} hit={hit:7d}/{tot:7d} = {hit / tot:6.4f}  "
          f"dist(log2): {sorted(dist.items())}")
    return hit / tot


def addr_stats(d, lo_f, hi_f, lo_r, hi_r):
    """返回 (flash 指针数, ram 指针数, 总 dword 数, 地址样 dword 位置列表)"""
    cf = cr = 0
    nd = 0
    pos = []
    for i in range(0, len(d) - 3, 4):
        v = d[i] | (d[i + 1] << 8) | (d[i + 2] << 16) | (d[i + 3] << 24)
        nd += 1
        if lo_f <= v < hi_f:
            cf += 1
            pos.append(i)
        elif lo_r <= v < hi_r:
            cr += 1
            pos.append(i)
    return cf, cr, nd, pos


def record_scan(name, d, lo_f, hi_f, lo_r, hi_r):
    """(addr, len) 或 (len, addr) 记录：addr 落在合法范围，len < 0x10000 且 >0"""
    n = len(d)
    a1 = l1 = 0
    for i in range(0, n - 7, 4):
        a = d[i] | (d[i + 1] << 8) | (d[i + 2] << 16) | (d[i + 3] << 24)
        b = d[i + 4] | (d[i + 5] << 8) | (d[i + 6] << 16) | (d[i + 7] << 24)
        aok = (lo_f <= a < hi_f) or (lo_r <= a < hi_r)
        bok = (lo_f <= b < hi_f) or (lo_r <= b < hi_r)
        if aok and 0 < b < 0x10000:
            a1 += 1
        if bok and 0 < a < 0x10000:
            l1 += 1
    nd = n // 4
    print(f"[rec] {name:<24} (addr,len)={a1}  (len,addr)={l1}  dwords={nd}  "
          f"rate={(a1 + l1) / nd:.4f}")


def stride_scan(name, d, lo_f, hi_f, lo_r, hi_r):
    n = len(d)
    for st in (2, 4, 8, 12, 16, 20, 24, 32, 64):
        vals = []
        for i in range(0, n - 3, st):
            vals.append(d[i] | (d[i + 1] << 8) | (d[i + 2] << 16) | (d[i + 3] << 24))
        if len(vals) < 10:
            continue
        al = sum(1 for v in vals if (lo_f <= v < hi_f) or (lo_r <= v < hi_r))
        inc = sum(1 for a, b in zip(vals, vals[1:]) if 0 < b - a <= 0x1000)
        eq = sum(1 for a, b in zip(vals, vals[1:]) if a == b) / max(1, len(vals) - 1)
        print(f"[stride] {name:<20} st={st:3d} n={len(vals):6d} addr_like={al / len(vals):.4f} "
              f"small_incr={inc / max(1, len(vals) - 1):.4f} dword_exact_eq={eq:.4f}")


def ascii_islands(d, lo, hi):
    """找长度>=8 的可打印串（含 0x09/0x0A/0x0D），输出位置与长度"""
    runs = []
    i = lo
    while i < hi:
        if 0x20 <= d[i] < 0x7F:
            j = i
            while j < hi and (0x20 <= d[j] < 0x7F or d[j] in (9, 10, 13)):
                j += 1
            if j - i >= 8:
                runs.append((i, j - i, d[i:min(j, i + 48)]))
            i = j
        else:
            i += 1
    return runs


def main():
    mcu = sys.argv[1]
    ref = sys.argv[2]
    d = open(mcu, "rb").read()
    r = open(ref, "rb").read()
    reg = d[0x2A0:0x30000]
    refreg = r[0x8000:0x3F000]
    random.seed(7)
    rnd = bytes(random.randrange(256) for _ in range(len(reg)))
    delstream = zlib.compress(refreg, 9)[2:-4]

    print("=" * 110)
    print("T8/compression C: LZ 结构 / 稀疏镜像 / 指针密度")
    print("=" * 110)

    for g in (3, 4, 8):
        print(f"--- gram 长度 {g}, 窗口 32KB ---")
        match_stats("TARGET 0x2A0-0x30000", reg, g)
        match_stats("REF Thumb", refreg, g)
        match_stats("DEFLATE(REF)", delstream, g)
        match_stats("RANDOM", rnd, g)

    print()
    print("--- 记录结构 (addr,len)/(len,addr) ---")
    record_scan("TARGET", reg, 0x10000, 0x33380, 0x10000000, 0x10010000)
    record_scan("REF", refreg, 0x8000, 0x40000, 0x20000000, 0x20010000)
    record_scan("DEFLATE(REF)", delstream, 0x10000, 0x33380, 0x10000000, 0x10010000)

    print()
    print("--- 固定 stride 结构 ---")
    stride_scan("TARGET", reg, 0x10000, 0x33380, 0x10000000, 0x10010000)
    stride_scan("REF", refreg, 0x8000, 0x40000, 0x20000000, 0x20010000)
    stride_scan("DEFLATE(REF)", delstream, 0x10000, 0x33380, 0x10000000, 0x10010000)

    print()
    print("--- 地址样 dword 密度 per 4KB ---")
    for name, blob, rng in [
        ("TARGET", reg, (0x10000, 0x33380, 0x10000000, 0x10010000)),
        ("REF", refreg, (0x8000, 0x40000, 0x20000000, 0x20010000)),
        ("DEFLATE(REF)", delstream, (0x10000, 0x33380, 0x10000000, 0x10010000)),
    ]:
        lo_f, hi_f, lo_r, hi_r = rng
        rows = []
        nblk = 0
        tot = 0
        for off in range(0, len(blob) - 4095, 4096):
            cf, cr, nd, _ = addr_stats(blob[off:off + 4096], lo_f, hi_f, lo_r, hi_r)
            rows.append((off, cf + cr))
            tot += cf + cr
            nblk += 1
        nonz = sum(1 for _, v in rows if v)
        print(f"[ptrblk] {name:<14} blocks={nblk} total={tot} nonzero_blocks={nonz} "
              f"mean/blk={tot / nblk:.1f} top: "
              f"{sorted(rows, key=lambda kv: -kv[1])[:8]}")

    print()
    print("--- 区内 ASCII 岛 (>=8 字节) ---")
    for name, blob, base in [("TARGET", reg, 0x2A0), ("REF", refreg, 0x8000)]:
        runs = ascii_islands(blob, 0, len(blob))
        print(f"[ascii] {name}: count={len(runs)}")
        for off, ln, s in runs[:20]:
            ctx = blob[max(0, off - 256):off + ln + 256]
            print(f"  fileoff=0x{base + off:06X} len={ln} H1(ctx±256)={h1(ctx):.2f} "
                  f"str={s!r}")

    print()
    print("--- 压缩流能否保留 ASCII: 统计 DEFLATE(REF) 中 >=8 可打印串 ---")
    runs = ascii_islands(delstream, 0, len(delstream))
    print(f"[ascii] DEFLATE(REF): count={len(runs)} (预期几乎为 0)")

    print()
    print("--- 区内 16 位半字高字节分布 (前 12) ---")
    for name, blob in [("TARGET", reg), ("REF", refreg), ("DEFLATE(REF)", delstream), ("RANDOM", rnd)]:
        hi = blob[1::2]
        top = " ".join(f"{v:02x}:{c * 100.0 / len(hi):.2f}%" for v, c in Counter(hi).most_common(12))
        print(f"[hi16] {name:<14} {top}")


if __name__ == "__main__":
    main()
