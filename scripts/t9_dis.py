#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t9_dis.py —— 反汇编 update.bin 主固件块中的指定区间

用法:
  python3 scripts/t9_dis.py <update.bin> <blk_start> <blk_end> [--find-prologue]
  blk_start/end 为块内偏移（可写 0x...）
  --find-prologue: 从 start 往前找最近的 STMFD sp!, {...} 作为函数序言并从此开始

输出: stdout（建议重定向到 docs/analysis/logs/T9-*.txt）
"""
import sys, os, struct, argparse
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM

BLKVA = 0x20000000


def load(path):
    with open(path, 'rb') as f:
        data = f.read()
    blk_off = struct.unpack_from('<I', data, 0x1c)[0]
    blk_size = struct.unpack_from('<I', data, 0x20)[0]
    return data[blk_off:blk_off + blk_size]


def find_prologue(blk, start, back=0x1000):
    lo = max(0, start - back)
    lo &= ~3
    for pos in range(lo, start, 4):
        w = struct.unpack_from('<I', blk, pos)[0]
        cond = w >> 28
        if cond not in (0xE,):        # 只要无条件执行区
            continue
        # STMFD sp!, {...} = 0xE92Dxxxx
        if (w & 0xFFFF0000) == 0xE92D0000:
            # 向上再找几条，看看是否还有相邻的 push
            return pos
    return start


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('binfile')
    ap.add_argument('start', type=lambda s: int(s, 0))
    ap.add_argument('end', type=lambda s: int(s, 0))
    ap.add_argument('--find-prologue', action='store_true')
    ap.add_argument('--back', type=lambda s: int(s, 0), default=0x1000)
    a = ap.parse_args()

    blk = load(a.binfile)
    s = a.start
    if a.find_prologue:
        s = find_prologue(blk, a.start, a.back)
        print(f"# 函数序言位置: blk 0x{s:x} (va 0x{BLKVA+s:08x})  引用点 0x{a.start:x}")
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    md.detail = False
    code = blk[s:a.end]
    for ins in md.disasm(code, BLKVA + s):
        off = ins.address - BLKVA
        print(f"{off:08x}: {ins.bytes.hex():>8}  {ins.mnemonic:<8} {ins.op_str}")


if __name__ == '__main__':
    main()
