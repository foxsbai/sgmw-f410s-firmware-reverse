#!/usr/bin/env python3
"""T8: 压缩 vs 加密 的判别统计。

对若干区间计算：
  H0    : 字节阶 0 熵
  H1|0  : 一阶条件熵（bytes/byte）
  novel3/6/8: n-gram 首次出现率（越高越像压缩/加密，越低越像结构化明文）
参考：随机数据 novel3≈1.0，真实 ARM 代码 novel3≈0.1-0.3。
用法: python3 scripts/t8_stats.py <ref_file:lo:hi> ...
"""
import math
import random
import sys


def H0(d):
    c = [0] * 256
    for x in d:
        c[x] += 1
    n = len(d)
    return -sum(v / n * math.log2(v / n) for v in c if v)


def H1(d):
    joint = {}
    c1 = [0] * 256
    for i in range(len(d) - 1):
        a, b = d[i], d[i + 1]
        joint[(a, b)] = joint.get((a, b), 0) + 1
        c1[a] += 1
    n = len(d) - 1
    h = 0.0
    for (a, b), v in joint.items():
        h -= v / n * math.log2(v / c1[a])
    return h


def novel(d, n):
    seen = set()
    nov = 0
    tot = 0
    for i in range(0, len(d) - n, 2):
        g = d[i:i + n]
        tot += 1
        if g in seen:
            continue
        seen.add(g)
        nov += 1
    return nov / max(tot, 1)


def report(name, d):
    if len(d) < 64:
        print(f"{name:<34} (too short)")
        return
    print(f"{name:<34} n={len(d):7d} H0={H0(d):5.2f} H1={H1(d):5.2f} "
          f"nov3={novel(d,3):5.3f} nov6={novel(d,6):5.3f} nov8={novel(d,8):5.3f} "
          f"prt={sum(32<=x<127 for x in d)/len(d):5.3f}")


def main():
    if len(sys.argv) == 1:
        print("用法: t8_stats.py <file>:<lo>:<hi> ...")
        return
    print(f"{'region':<34} {'':>9} {'':>8} {'':>8} {'':>9} {'':>9} {'':>9}")
    for spec in sys.argv[1:]:
        p, _, r = spec.partition(":")
        d = open(p, "rb").read()
        if r:
            a, _, b = r.partition(":")
            d = d[int(a, 0):int(b, 0)]
        report(spec, d)
    random.seed(1)
    report("RANDOM 200KB", bytes(random.randrange(256) for _ in range(200000)))
    report("ZEROS 200KB", bytes(200000))
    # 合成"Thumb 代码"参照：取本仓库 update.bin 的 ARM 区 + 全文件
    try:
        u = open("extracted/soc/update.bin", "rb").read()
        report("update.bin(ARM) full", u)
    except OSError:
        pass


if __name__ == "__main__":
    main()
