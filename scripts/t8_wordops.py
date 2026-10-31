#!/usr/bin/env python3
"""T8: 半字级可逆变换穷举（改变字节直方图，故 T7 的"字节多重集"论证不覆盖）。

覆盖：rot16-k(k=1..15)、revbits16、delta16、add16 常数穷举(65536)。
评分: b5%、70 47 数、BL 对数。真实代码区约 b5 2-5%、BL 数千。
用法: python3 scripts/t8_wordops.py <file> [lo] [hi]
"""
import sys
from collections import Counter


def score(b):
    n = len(b)
    b5 = b.count(0xB5) / n * 100
    lr = sum(1 for i in range(n - 1) if b[i] == 0x70 and b[i + 1] == 0x47)
    bl = 0
    for i in range(0, n - 3, 2):
        if 0xF0 <= b[i + 1] <= 0xF7 and 0xF8 <= b[i + 3] <= 0xFF:
            bl += 1
    return b5, lr, bl


def main():
    path = sys.argv[1]
    d = open(path, "rb").read()
    lo = int(sys.argv[2], 0) if len(sys.argv) > 2 else 0x2A0
    hi = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x30000
    seg = d[lo:hi]
    n = len(seg) // 2 * 2
    w = [seg[i] | (seg[i + 1] << 8) for i in range(0, n, 2)]
    hw = len(w)
    print(f"{path} 0x{lo:x}-0x{hi:x} halfwords={hw}")
    print(f"{'variant':>14} {'b5%':>7} {'bx_lr':>7} {'bl':>7}")
    print(f"{'identity':>14} {score(seg)[0]:7.2f} {score(seg)[1]:7d} {score(seg)[2]:7d}")

    res = []
    for k in range(1, 16):
        r = bytes(x for v in w for x in (((v << k) | (v >> (16 - k))) & 0xFFFF).to_bytes(2, "little"))
        b, l, x = score(r)
        res.append((x, b, l, f"rot16-{k}"))
    r = bytes(x for v in w for x in int(f"{v:016b}"[::-1], 2).to_bytes(2, "little"))
    b, l, x = score(r); res.append((x, b, l, "revbits16"))
    di = bytes(x for i, v in enumerate(w) for x in ((v - w[i - 1]) & 0xFFFF if i else v).to_bytes(2, "little"))
    b, l, x = score(di); res.append((x, b, l, "delta16"))

    # add16 常数穷举：先用半字直方图 + 低/高字节匹配做 O(65536*512)
    hist = Counter(w)
    low_sum = [[0] * 256 for _ in range(256)]   # low_sum[kb][Kb]
    for v, c in hist.items():
        low_sum[v & 0xFF][(v - 0) & 0xFF] += c
    # 直接枚举：b5 计数(K) = sum_{d, (d-K)&0xff==0xb5} hist[d] + (d-K)>>8==0xb5
    scores = []
    for K in range(65536):
        t = 0
        kl = (K + 0xB5) & 0xFF
        kh = (K >> 8) & 0xFF
        th = (0xB5 << 8) | kl          # 低字节匹配的所有 d 形如 ...
        for lo_ in range(256):
            t += hist[(kh << 8) | (lo_ ^ 0)] if False else 0
        # 低字节匹配: d 的低字节 = (K+0xB5)&0xff，高字节任意
        for h in range(256):
            t += hist[(h << 8) | kl]
        # 高字节匹配: d 的高字节 = ((K>>8)+0xB5)&0xff，低字节任意
        kh2 = (kh + 0xB5) & 0xFF
        for l2 in range(256):
            t += hist[(kh2 << 8) | l2]
        scores.append((t, K))
    scores.sort(reverse=True)
    print("\n== add16 常数穷举：b5 计数最高的 10 个 K ==")
    for t, K in scores[:10]:
        r = bytes(x for v in w for x in ((v - K) & 0xFFFF).to_bytes(2, "little"))
        b, l, x = score(r)
        print(f"  K=0x{K:04x}  估计b5={t:6d}  实测b5={b:5.2f}%  bx_lr={l:5d}  bl={x:5d}")

    print("\n== 其它变换（按 bl 排序）==")
    for x, b, l, name in sorted(res, reverse=True)[:12]:
        print(f"{name:>14} {b:7.2f} {l:7d} {x:7d}")


if __name__ == "__main__":
    main()
