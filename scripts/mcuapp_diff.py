#!/usr/bin/env python3
"""T7: v1_06 / v1_09 两份 mcuapp.bin 的差分对齐。

两版是同源码不同硬件变体，若编码是"位置相关的滚码"，同偏移处密文应高度相似；
若两版明文几乎相同，差分后应出现很长的零区。
用法: python3 scripts/mcuapp_diff.py <a> <b>
"""
import sys


def main():
    a = open(sys.argv[1], "rb").read()
    b = open(sys.argv[2], "rb").read()
    n = min(len(a), len(b))
    print(f"a={len(a)} b={len(b)} common={n}")

    # 同偏移相等统计
    eq = sum(1 for i in range(n) if a[i] == b[i])
    print(f"同偏移相等字节: {eq}/{n} = {eq/n*100:.2f}%")

    # 相同偏移下的连续相等 run
    runs, i = [], 0
    while i < n:
        if a[i] == b[i]:
            j = i
            while j < n and a[j] == b[j]:
                j += 1
            if j - i >= 16:
                runs.append((i, j - i))
            i = j
        else:
            i += 1
    print(f"相等 run(>=16B): {len(runs)} 段, 合计 {sum(l for _, l in runs)} B")
    for off, ln in runs[:15]:
        print(f"  {off:06x} len={ln:5d}")

    # 平移对齐：在 [-0x400,0x400] 内找使相等率最高的 delta
    print("\n== 平移对齐 ==")
    best = []
    for delta in range(-0x400, 0x401):
        lo = max(0, -delta)
        hi = min(n, n - delta)
        if hi - lo < 1000:
            continue
        s = sum(1 for i in range(lo, hi, 7) if a[i] == b[i + delta])
        best.append((s / ((hi - lo) // 7), delta))
    best.sort(reverse=True)
    for r, d in best[:6]:
        print(f"  delta={d:+6d} 相等率={r*100:5.2f}%")

    # 差分后的零区（在最优 delta 下）
    d0 = best[0][1]
    print(f"\n== 最优 delta={d0:+d} 下各 4KB 桶的相等率 ==")
    lo = max(0, -d0)
    hi = min(n, n - d0)
    for s in range(lo, hi, 0x1000):
        e = min(s + 0x1000, hi)
        if e - s < 0x100:
            continue
        k = sum(1 for i in range(s, e) if a[i] == b[i + d0])
        bar = "#" * int(k / (e - s) * 40)
        print(f"  {s:06x} {k/(e-s)*100:5.1f}% {bar}")

    # 头部 dword 对比
    print("\n== 前 0x40 dword 对比 (a | b | xor) ==")
    for i in range(0, 0x40, 4):
        x = int.from_bytes(a[i:i + 4], "little")
        y = int.from_bytes(b[i:i + 4], "little")
        print(f"  {i:04x} {x:08x} {y:08x} {x^y:08x}")


if __name__ == "__main__":
    main()
