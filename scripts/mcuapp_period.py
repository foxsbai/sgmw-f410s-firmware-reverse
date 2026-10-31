#!/usr/bin/env python3
"""T7: 检测周期性变换（位置相关的滚动 key）。

思路：若 cipher[i] = plain[i] XOR key[i % p]，则每个同余类 r 的字节直方图
都是同一个"明文直方图"的循环平移，平移量 = key[r]。因此对每个 p，
取第 0 类为基准，求其它类到基准的最佳循环平移，若残差很小则判定周期成立，
并直接读出 key。

用法: python3 scripts/mcuapp_period.py <file> [start] [end]
"""
import sys
from collections import Counter


def hist_class(d, p, r, lo, hi):
    h = [0] * 256
    for i in range(lo + ((r - lo) % p), hi, p):
        h[d[i]] += 1
    return h


def best_shift(h0, hr):
    """返回 (shift, 残差比) 使 hr[v] ≈ h0[(v+shift)&255]。"""
    n = sum(hr) or 1
    best = (0, 1e9)
    for s in range(256):
        err = 0
        for v in range(256):
            if hr[v]:
                err += abs(hr[v] - h0[(v + s) & 255])
        if err < best[1]:
            best = (s, err)
    return best[0], best[1] / (2 * n)


def main():
    path = sys.argv[1]
    d = open(path, "rb").read()
    lo = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0
    hi = int(sys.argv[3], 0) if len(sys.argv) > 3 else len(d)
    print(f"{path} range 0x{lo:x}..0x{hi:x} ({hi-lo} B)")
    print(f"{'p':>5} {'最大残差':>8} {'平均残差':>8}  keys(first 24)")
    for p in (1, 2, 3, 4, 5, 6, 7, 8, 12, 16, 24, 32, 48, 64):
        h0 = hist_class(d, p, 0, lo, hi)
        shifts, errs = [], []
        for r in range(1, p):
            s, e = best_shift(h0, hist_class(d, p, r, lo, hi))
            shifts.append(s)
            errs.append(e)
        mx = max(errs) if errs else 0
        av = sum(errs) / len(errs) if errs else 0
        print(f"{p:5d} {mx:8.3f} {av:8.3f}  {''.join(f'{s:02x} ' for s in shifts[:24])}")

    # 半字高字节分布（Thumb 指令高字节）
    print("\n== 每个 16-bit 半字的高字节分布 top16 ==")
    hh = Counter()
    for i in range(lo & ~1, hi - 1, 2):
        hh[d[i + 1]] += 1
    n = sum(hh.values())
    for v, c in hh.most_common(16):
        print(f"  {v:02x} {c:7d} {c/n*100:5.2f}%")

    # 每 4 字节的第 4 字节（dword 高字节）分布，找 0x10 (0x10xxxxxx SRAM) 之类
    print("\n== 每个 dword 高字节分布 top8 ==")
    hd = Counter()
    for i in range(lo & ~3, hi - 3, 4):
        hd[d[i + 3]] += 1
    n = sum(hd.values())
    for v, c in hd.most_common(8):
        print(f"  {v:02x} {c:7d} {c/n*100:5.2f}%")


if __name__ == "__main__":
    main()
