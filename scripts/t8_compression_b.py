#!/usr/bin/env python3
"""T8/compression B: 0x30700 低值表到底是什么 + 全文件 DEFLATE 扫描。

测试项：
 1. 0x30600-0x30800 的 RLE 形态（真实分组）
 2. Kraft 和：若表是"码长表"，sum(2^-len) 必须 <= 1；对任意子切片/整体/平移解释都试
 3. "位宽表"假设：用表值当 bit 宽度去切 0x2A0 等起点的数据，看输出是否像 Thumb
 4. DEFLATE 动态 Huffman 头扫描（0x30600-0x30800 每个 bit 偏移）
 5. 全代码区 raw-deflate / zlib 流扫描（每个字节偏移）
 6. 通用压缩器 magic 扫描（gzip/xz/bz2/zstd/lz4/7z）
 7. 表在文件中的重复出现位置
用法: python3 -I scripts/t8_compression_b.py <mcuapp.bin>
"""
import sys
import math
import zlib
from collections import Counter


def h0(d):
    n = len(d)
    if not n:
        return 0.0
    c = Counter(d)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def rle(b, base):
    out = []
    i = 0
    while i < len(b):
        j = i
        while j < len(b) and b[j] == b[i]:
            j += 1
        out.append((base + i, b[i], j - i))
        i = j
    return out


def hexdump(d, start, end, out):
    for off in range(start, end, 16):
        chunk = d[off:off + 16]
        h = " ".join(f"{x:02x}" for x in chunk)
        a = "".join(chr(x) if 32 <= x < 127 else "." for x in chunk)
        out.write(f"{off:06X}: {h:<47}  {a}\n")


class BR:
    def __init__(self, data, bitpos, nbits):
        self.d = data
        self.p = bitpos
        self.end = nbits

    def read(self, n):
        if self.p + n > self.end:
            raise EOFError
        v = 0
        for i in range(n):
            v |= ((self.d[self.p >> 3] >> (self.p & 7)) & 1) << i
            self.p += 1
        return v


def kraft(vals):
    return sum(2.0 ** (-v) for v in vals if 0 <= v <= 40)


def dynamic_header_ok(data, bitoff, nbits):
    try:
        br = BR(data, bitoff, nbits)
        hlit = br.read(5)
        hdist = br.read(5)
        hclen = br.read(4)
        if hlit > 29 or hdist > 29:
            return None
        ncl = hclen + 4
        order = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15]
        cl = [0] * 19
        for k in range(ncl):
            cl[order[k]] = br.read(3)
        ks = kraft([v for v in cl if v])
        nz = sum(1 for v in cl if v)
        if 0 < ks <= 1.0000001 and nz >= 2:
            return (hlit, hdist, hclen, round(ks, 4), nz, cl)
    except (EOFError, IndexError):
        return None
    return None


def try_raw_deflate(data, off, cap=0x4000, maxout=8192):
    try:
        o = zlib.decompressobj(-15)
        out = o.decompress(data[off:off + cap], maxout)
        if len(out) >= 64:
            return (len(out), o.eof, len(o.unconsumed_tail))
    except Exception:
        return None
    return None


def metrics(name, d, out):
    n = len(d)
    if n < 16:
        out.write(f"[slice] {name}: too short\n")
        return
    b5 = d.count(0xB5) / n
    bx = sum(1 for i in range(n - 1) if d[i] == 0x70 and d[i + 1] == 0x47)
    prt = sum(1 for x in d if 0x20 <= x < 0x7F) / n
    hi = d[1::2]
    hi40 = sum(1 for v in hi if 0x40 <= v <= 0xBF) / max(1, len(hi))
    out.write(f"[slice] {name:<44} n={n:5d} H0={h0(d):5.2f} prt={prt:5.3f} "
              f"b5={b5 * 100:5.2f}% bx_lr={bx:4d} hiB40..BF={hi40:5.3f} "
              f"top4={' '.join(f'{v:02x}' for v, _ in Counter(d).most_common(4))}\n")


def slice_by_widths(data, start_byte, widths, maxsym=5000):
    out = bytearray()
    bitpos = start_byte * 8
    nbits = len(data) * 8
    wi = 0
    while len(out) < maxsym:
        w = widths[wi % len(widths)]
        if w <= 0 or w > 64 or bitpos + w > nbits:
            break
        v = 0
        for k in range(w):
            v = (v << 1) | ((data[(bitpos + k) >> 3] >> (7 - ((bitpos + k) & 7))) & 1)
        out.append(v & 0xFF)
        bitpos += w
        wi += 1
    return bytes(out)


def main():
    path = sys.argv[1]
    d = open(path, "rb").read()
    log = open(sys.argv[2], "w")
    W = log.write

    W("=" * 100 + "\n")
    W("T8/compression B: 0x30700 表性质 + DEFLATE 扫描\n")
    W("=" * 100 + "\n\n")

    # 1. hexdump + RLE
    W("--- 1) 0x30600-0x30840 hexdump ---\n")
    hexdump(d, 0x30600, 0x30840, log)
    W("\n--- 1b) 0x30600-0x30840 RLE ---\n")
    for off, v, n in rle(d[0x30600:0x30840], 0x30600):
        W(f"  0x{off:06X}  val=0x{v:02X}  run={n}\n")

    # 2. 表值提取 + Kraft
    W("\n--- 2) 0x30700 表：Kraft 检验（码长表假设） ---\n")
    # 从 0x30700 起，收集直到遇到 0x80
    i = 0x30700
    vals = []
    while i < len(d) and d[i] <= 0x21:
        vals.append(d[i])
        i += 1
        if len(vals) > 200:
            break
    W(f"  table 0x30700..0x{i - 1:06X}  len={len(vals)}  values={vals}\n")
    W(f"  distinct={sorted(set(vals))}  multiset={sorted(Counter(vals).items())}\n")
    ks = kraft(vals)
    W(f"  Kraft(all, values as code lengths) = {ks:.4f}   (prefix code 要求 <=1)\n")
    for sh in (-2, -1, 1, 2):
        vv = [v + sh for v in vals]
        W(f"  Kraft(shift {sh:+d}) = {kraft(vv):.4f}\n")
    W(f"  sum(values)={sum(vals)}  min={min(vals)} max={max(vals)}\n")
    W(f"  counts by value: {sorted(Counter(vals).items())}\n")

    # 子切片 Kraft 扫描：是否存在任何 4..64 长的子切片能当码长表
    W("\n--- 2b) 0x30600-0x30800 内所有 4..64 长子切片做 Kraft<=1 检验 ---\n")
    passed = []
    for s in range(0x30600, 0x30800):
        for L in range(4, 65):
            if s + L > len(d):
                break
            sub = list(d[s:s + L])
            if max(sub) > 40:
                continue
            k2 = kraft(sub)
            if k2 <= 1.0000001 and len(set(sub)) >= 2:
                passed.append((hex(s), L, round(k2, 4), sorted(set(sub))))
    W(f"  通过数量={len(passed)}  (随机数据下大量子切片也会通过, 需看是否构成合理 19/286/30 符号表)\n")
    for p in passed[:20]:
        W(f"    {p}\n")

    # 3. 位宽切流测试
    W("\n--- 3) 位宽表假设：用表值当 bit 宽度切流 ---\n")
    widths_raw = vals
    widths_low3 = [max(1, v & 7) for v in vals]
    widths_minus2 = [max(1, v - 2) for v in vals]
    group_widths = [7, 10, 7, 6, 20, 6, 6, 18, 6]
    starts = [0x2A0, 0x400, 0x800, 0xD00, 0x1BC00, 0x30000, 0x30756]
    for nm, ws in [("raw", widths_raw), ("v&7", widths_low3), ("v-2", widths_minus2),
                   ("grouplen", group_widths), ("const8", [8])]:
        for st in starts:
            sym = slice_by_widths(d, st, ws)
            metrics(f"widths={nm} start=0x{st:05X}", sym, log)

    # 4. DEFLATE 动态头扫描
    W("\n--- 4) DEFLATE 动态 Huffman 头扫描 (0x30600-0x30800) ---\n")
    nbits = len(d) * 8
    hits = []
    for bo in range(0x30600 * 8, 0x30800 * 8):
        r = dynamic_header_ok(d, bo, nbits)
        if r:
            hits.append((hex(bo), r))
    W(f"  通过数量={len(hits)}\n")
    for h in hits[:30]:
        W(f"    {h}\n")

    # 5. raw deflate / zlib 全代码区扫描
    W("\n--- 5) 全代码区 DEFLATE 流扫描 (每字节偏移, 0x2A0-0x30000) ---\n")
    good = []
    n = 0
    for off in range(0x2A0, 0x30000):
        r = try_raw_deflate(d, off)
        n += 1
        if r:
            good.append((hex(off), r))
    W(f"  尝试 {n} 个 raw-deflate 流起点, 产出>=64B 的: {len(good)}\n")
    for g in good[:20]:
        W(f"    {g}\n")
    # zlib 带头扫描
    zgood = []
    for off in range(0x2A0, 0x30000):
        if d[off] & 0x0F == 8 and ((d[off] << 8) | d[off + 1]) % 31 == 0:
            try:
                o = zlib.decompressobj()
                out = o.decompress(d[off:off + 0x4000], 8192)
                if len(out) >= 64:
                    zgood.append((hex(off), len(out), o.eof))
            except Exception:
                pass
    W(f"  尝试 zlib 头合法的起点(自动筛选), 产出>=64B 的: {len(zgood)}\n")
    for g in zgood[:20]:
        W(f"    {g}\n")

    # 6. magic 扫描
    W("\n--- 6) 压缩容器 magic 扫描（全文件） ---\n")
    magics = {
        "gzip 1f8b": b"\x1f\x8b",
        "xz fd377a585a00": b"\xfd7zXZ\x00",
        "bzip2 BZh": b"BZh",
        "zstd 28b52ffd": b"\x28\xb5\x2f\xfd",
        "lz4frame 04224d18": b"\x04\x22\x4d\x18",
        "7z 377abcaf": b"7z\xbc\xaf\x27\x1c",
        "rar Rar!": b"Rar!",
        "zip PK": b"PK\x03\x04",
        "lzma alone 5d00008000": b"\x5d\x00\x00\x80\x00",
    }
    for name, m in magics.items():
        pos = []
        s = 0
        while True:
            p = d.find(m, s)
            if p < 0:
                break
            pos.append(p)
            s = p + 1
            if len(pos) > 10:
                break
        W(f"  {name:<26} hits={[hex(x) for x in pos]}\n")

    # 7. 表重复
    W("\n--- 7) 表的重复出现 ---\n")
    for L in (8, 12, 16, 24, 32):
        pat = bytes(vals[:L])
        pos = []
        s = 0
        while True:
            p = d.find(pat, s)
            if p < 0:
                break
            pos.append(hex(p))
            s = p + 1
        W(f"  prefix len={L:2d} ({pat.hex()}): {pos}\n")

    # 8. 表与数据区 0x30000+ 的关系
    W("\n--- 8) 表值 vs 0x30000 数据区字节分布 ---\n")
    tail = d[0x30000:0x33380]
    W(f"  table multiset: {sorted(Counter(vals).items())}\n")
    W(f"  tail  byte hist top20: {sorted(Counter(tail).items(), key=lambda kv: -kv[1])[:20]}\n")
    W(f"  tail 中值 0x02..0x21 的占比: "
      f"{sum(1 for x in tail if 2 <= x <= 0x21) / len(tail):.4f}\n")
    W(f"  table 值在 tail 中的出现次数: "
      f"{ {v: tail.count(v) for v in sorted(set(vals))} }\n")

    log.close()


if __name__ == "__main__":
    main()
