#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t9_map.py —— update.bin 主固件块（0x40000 起，块大小取自 UPDF 头 +0x20）代码/数据测绘

方法：
  - 4 KB 窗口线性反汇编（ARM/A32），统计"能连续解码的指令数"与"可解码指令占比"
  - 同时算字节熵、可打印率
输出：docs/analysis/logs/T9-map.txt（详表）+ stdout 摘要

基址约定（T3 已证）：块内偏移 r <-> vaddr 0x20000000+r <-> 文件 0x40000+r
"""
import sys, os, math, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(path):
    with open(path, 'rb') as f:
        data = f.read()
    blk_off = struct.unpack_from('<I', data, 0x1c)[0]
    blk_size = struct.unpack_from('<I', data, 0x20)[0]
    return data, blk_off, blk_size


def entropy(b):
    if not b:
        return 0.0
    c = [0] * 256
    for x in b:
        c[x] += 1
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c if v)


def printable(b):
    if not b:
        return 0.0
    return sum(1 for x in b if 32 <= x < 127 or x in (9, 10, 13)) / len(b)


def main(path, out=None):
    data, blk_off, blk_size = load(path)
    blk = data[blk_off:blk_off + blk_size]
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    md.detail = False

    W = 0x1000
    rows = []
    for off in range(0, len(blk), W):
        chunk = blk[off:off + W]
        # 线性解码：统计完全解码成功的指令字节覆盖
        insns = list(md.disasm(chunk, 0x20000000 + off))
        covered = sum(i.size for i in insns)
        n = len(insns)
        # 前 16 条里是否有一条能连续走到窗口末尾
        rows.append({
            'off': off,
            'n': n,
            'ipw': n / (len(chunk) / 4.0) if chunk else 0,   # 指令/理论最大
            'cover': covered / len(chunk) if chunk else 0,
            'ent': entropy(chunk),
            'prt': printable(chunk),
        })

    lines = []
    lines.append(f"file={path}")
    lines.append(f"block_off=0x{blk_off:x} block_size=0x{blk_size:x} ({blk_size})")
    lines.append(f"{'blkoff':>9} {'n_insn':>6} {'insn/max':>8} {'cover':>6} {'H':>5} {'prt':>5}  class")
    prev_cls = None
    segs = []
    for r in rows:
        cls = 'CODE' if r['cover'] > 0.90 else ('DATA' if r['cover'] < 0.30 else 'MIX')
        lines.append(f"{r['off']:>9x} {r['n']:>6} {r['ipw']:>8.3f} {r['cover']:>6.3f} {r['ent']:>5.2f} {r['prt']:>5.3f}  {cls}")
        if cls != prev_cls:
            segs.append([r['off'], r['off'], cls])
            prev_cls = cls
        else:
            segs[-1][1] = r['off']

    print(f"块: 0x{blk_off:x}..0x{blk_off+blk_size:x}  大小 {blk_size} ({blk_size/1048576:.2f} MB)")
    print(f"窗口 {W} 字节, 共 {len(rows)} 个")
    print("段（按 4KB 窗口的线性解码覆盖率分类, >90%=CODE, <30%=DATA）:")
    for a, b, c in segs:
        print(f"  {a:>8x}..{b+W:>8x}  {c}   ({(b+W-a)//1024} KB)")

    # 纯代码段定义：cover>=0.999 的连续窗口
    good = [r for r in rows if r['cover'] >= 0.999]
    print(f"\n完全线性可解码窗口数: {len(good)} / {len(rows)}")
    print("前 40 个:", [hex(r['off']) for r in good[:40]])

    if out:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, 'w') as f:
            f.write('\n'.join(lines) + '\n')
        print(f"\n详表 -> {out}")


if __name__ == '__main__':
    p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'extracted/instrument/v1_09/update.bin')
    o = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'docs/analysis/logs/T9-map.txt')
    main(p, o)
