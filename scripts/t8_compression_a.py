#!/usr/bin/env python3
"""T8/compression A: 代码区(0x2A0-0x30000) 的信息论画像 + 可压缩性 + 压缩输出基线。

核心判据：
  1) 若该区是任何"压缩输出"，则它自身不该再被通用压缩器显著压缩（可压缩性≈0），
     且 H0/H1 应接近 8（deflate/lzma 输出的实测基线由脚本同时给出）。
  2) 逐 4KB 的 H0/H1，与真实 Thumb 代码、随机数据、deflate(真实代码) 三者对比。
  3) 偶/奇字节（16 位半字的低/高字节）分布：真代码强不对称，压缩流对称。
  4) 自相关（lag 1..1024）：明文有局部相关，压缩流 ≈ 0。
用法: python3 -I scripts/t8_compression_a.py <mcuapp.bin> <fsl_app.bin>
"""
import sys
import math
import random
import zlib
import bz2
import lzma
from collections import Counter


def h0(d):
    n = len(d)
    if not n:
        return 0.0
    c = Counter(d)
    return -sum(v / n * math.log2(v / n) for v in c.values())


def h1(d):
    n = len(d) - 1
    if n <= 0:
        return 0.0
    c = Counter(zip(d, d[1:]))
    c1 = Counter(d[:-1])
    return -sum(v / n * math.log2(v / c1[a]) for (a, b), v in c.items())


def h2(d):
    n = len(d) - 2
    if n <= 0:
        return 0.0
    tri = Counter(zip(d, d[1:], d[2:]))
    bi = Counter(zip(d, d[1:]))
    return -sum(v / n * math.log2(v / bi[(a, b)]) for (a, b, c), v in tri.items())


def comp_sizes(d):
    z = len(zlib.compress(d, 9))
    b = len(bz2.compress(d, 9))
    x = len(lzma.compress(d, preset=9))
    return z, b, x


def profile(name, d, lo_flash, hi_flash, lo_ram, hi_ram):
    n = len(d)
    hs, h1v, h2v = h0(d), h1(d), h2(d)
    prt = sum(1 for x in d if 0x20 <= x < 0x7F) / n
    b5 = d.count(0xB5) / n
    bx = sum(1 for i in range(n - 1) if d[i] == 0x70 and d[i + 1] == 0x47)
    z, b, x = comp_sizes(d)
    nd = n // 4
    cf = cr = 0
    for i in range(0, n - 3, 4):
        v = d[i] | (d[i + 1] << 8) | (d[i + 2] << 16) | (d[i + 3] << 24)
        if lo_flash <= v < hi_flash:
            cf += 1
        elif lo_ram <= v < hi_ram:
            cr += 1
    ef = nd * (hi_flash - lo_flash) / 2 ** 32
    er = nd * (hi_ram - lo_ram) / 2 ** 32
    print(f"{name:<30} n={n:7d} H0={hs:5.3f} H1={h1v:5.3f} H2={h2v:5.3f} "
          f"o1={h1v / 8:5.3f} prt={prt:5.3f} b5={b5 * 100:5.2f}% bx={bx:5d} "
          f"zlib={z / n:5.3f} bz2={b / n:5.3f} lzma={x / n:5.3f} "
          f"ptrF={cf:5d}(exp{ef:5.1f}) ptrR={cr:5d}(exp{er:5.1f})")
    return hs, h1v


def blocks_profile(name, d, bs=4096):
    rows = []
    for i in range(0, len(d), bs):
        blk = d[i:i + bs]
        if len(blk) < 512:
            continue
        rows.append((i, h0(blk), h1(blk), sum(1 for x in blk if 0x20 <= x < 0x7F) / len(blk)))
    hs = [r[1] for r in rows]
    h1s = [r[2] for r in rows]
    pr = [r[3] for r in rows]
    print(f"[blocks] {name}: nblk={len(rows)} H0 min/mean/max = "
          f"{min(hs):.2f}/{sum(hs) / len(hs):.2f}/{max(hs):.2f}  "
          f"H1 min/mean/max = {min(h1s):.2f}/{sum(h1s) / len(h1s):.2f}/{max(h1s):.2f}  "
          f"prt min/mean/max = {min(pr):.3f}/{sum(pr) / len(pr):.3f}/{max(pr):.3f}")
    for off, a, b, p in rows:
        print(f"[blk] {name} 0x{off:06X} H0={a:5.3f} H1={b:5.3f} prt={p:5.3f}")


def split_stats(name, d):
    ev = d[0::2]
    od = d[1::2]
    ce, co = Counter(ev), Counter(od)
    t8e = " ".join(f"{v:02x}:{c * 100.0 / len(ev):.1f}%" for v, c in ce.most_common(8))
    t8o = " ".join(f"{v:02x}:{c * 100.0 / len(od):.1f}%" for v, c in co.most_common(8))
    hb = od
    lo40_bf = sum(1 for v in hb if 0x40 <= v <= 0xBF) / len(hb)
    print(f"[split] {name:<26} H0(lowbyte)={h0(ev):5.3f} H0(highbyte)={h0(od):5.3f} "
          f"hiB_in_40..BF={lo40_bf:5.3f}")
    print(f"[split] {name} low  top8: {t8e}")
    print(f"[split] {name} high top8: {t8o}")


def autocorr(name, d, maxlag=1024, samples=6000, step=1):
    """等值率 at lag L（采样）。压缩/加密应≈1/256=0.0039。"""
    n = len(d)
    out = []
    for L in range(1, maxlag + 1):
        m = n - L
        if m <= 0:
            break
        cnt = 0
        tot = min(samples, m)
        stride = max(1, m // tot)
        idx = 0
        same = 0
        for i in range(0, m, stride):
            if d[i] == d[i + L]:
                same += 1
            idx += 1
        out.append((same / idx, L))
    out.sort(reverse=True)
    top = " ".join(f"Lag{L}:{r:.3f}(x{r / 0.003906:.0f})" for r, L in out[:10])
    print(f"[acf] {name:<28} top10: {top}")
    print(f"[acf] {name} lag2={dict((L, r) for r, L in out).get(2, -1):.3f} "
          f"lag4={dict((L, r) for r, L in out).get(4, -1):.3f} "
          f"lag8={dict((L, r) for r, L in out).get(8, -1):.3f}")
    return out


def main():
    mcu = sys.argv[1]
    ref = sys.argv[2]
    d = open(mcu, "rb").read()
    r = open(ref, "rb").read()
    reg = d[0x2A0:0x30000]
    refreg = r[0x8000:0x3F000]
    random.seed(20261101)
    rnd = bytes(random.randrange(256) for _ in range(len(reg)))
    defl = zlib.compress(refreg, 9)
    # 去 2 字节 zlib 头 / 4 字节 adler，得到纯 deflate 码流
    delstream = defl[2:-4]

    print("=" * 120)
    print("T8/compression A: 信息论画像 / 可压缩性 / 压缩输出基线")
    print("=" * 120)
    print("判读要点: 若某区是压缩输出, 其 zlib/bz2/lzma 比值应≈1.00, H0/H1 应≈8/7.9, 可打印率≈0.37")
    print()
    # 参照范围：fsl_app flash 0x8000-0x40000, RAM 0x20000000 区
    profile("TARGET 0x2A0-0x30000", reg, 0x10000, 0x33380, 0x10000000, 0x10010000)
    profile("REF Thumb fsl 0x8000-", refreg, 0x8000, 0x40000, 0x20000000, 0x20010000)
    profile("RANDOM (same size)", rnd, 0x10000, 0x33380, 0x10000000, 0x10010000)
    profile("DEFLATE(REF) output", delstream, 0x10000, 0x33380, 0x10000000, 0x10010000)
    profile("TARGET whole file", d, 0x10000, 0x33380, 0x10000000, 0x10010000)
    profile("TARGET tail 0x30000-", d[0x30000:], 0x10000, 0x33380, 0x10000000, 0x10010000)
    profile("TARGET head 0x0-0x2A0", d[0:0x2A0], 0x10000, 0x33380, 0x10000000, 0x10010000)

    print()
    blocks_profile("TARGET", reg)
    blocks_profile("REF", refreg, bs=4096)

    print()
    split_stats("TARGET", reg)
    split_stats("REF", refreg)
    split_stats("DEFLATE(REF)", delstream)
    split_stats("RANDOM", rnd)

    print()
    autocorr("TARGET", reg)
    autocorr("REF", refreg)
    autocorr("DEFLATE(REF)", delstream)
    autocorr("RANDOM", rnd)

    # 压缩器"再压缩"细节：对已知压缩流再压应几乎不变
    print()
    for name, blob in [("TARGET", reg), ("REF", refreg), ("DEFLATE(REF)", delstream), ("RANDOM", rnd)]:
        z9 = len(zlib.compress(blob, 9))
        z1 = len(zlib.compress(blob, 1))
        x = len(lzma.compress(blob, preset=9))
        print(f"[recomp] {name:<14} len={len(blob):7d} zlib9={z9:7d}({z9 / len(blob):.4f}) "
              f"zlib1={z1:7d}({z1 / len(blob):.4f}) lzma={x:7d}({x / len(blob):.4f})")

    # 字节直方图 top
    print()
    c = Counter(reg)
    top = " ".join(f"{v:02x}:{n * 100.0 / len(reg):.2f}%" for v, n in c.most_common(40))
    print(f"[hist] TARGET top40: {top}")
    print(f"[hist] TARGET distinct={len(c)} zero={c[0] * 100.0 / len(reg):.2f}%")
    c2 = Counter(refreg)
    top2 = " ".join(f"{v:02x}:{n * 100.0 / len(refreg):.2f}%" for v, n in c2.most_common(20))
    print(f"[hist] REF top20: {top2}")
    print(f"[hist] REF distinct={len(c2)} zero={c2[0] * 100.0 / len(refreg):.2f}%")


if __name__ == "__main__":
    main()
