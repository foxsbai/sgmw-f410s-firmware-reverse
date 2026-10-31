#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t23_xref.py —— 对主固件块里的指定字符串做交叉引用（ARM32）

用法:
    python3 scripts/t23_xref.py <update.bin> "字符串1" "字符串2" ...

对每个字符串：
  1) 在块内找它出现的所有偏移（可能多个）
  2) 把 vaddr 作为立即数找字面量池槽
  3) 找引用该槽的 LDR Rd,[pc,#imm]，或直接 ADD/SUB Rd,pc,#imm
  4) 回溯最近一个函数序言（push {...,lr}）
输出：命中列表（供人工反汇编）
"""
import os
import re
import struct
import sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VA = 0x20000000


def load_block(path):
    with open(path, 'rb') as f:
        d = f.read()
    off = struct.unpack_from('<I', d, 0x1c)[0]
    size = struct.unpack_from('<I', d, 0x20)[0]
    return d[off:off + size]


def nearest_prologue(blk, pos, back=0x2000):
    best = None
    for p in range(max(0, pos - back) & ~3, pos, 4):
        w = struct.unpack_from('<I', blk, p)[0]
        if (w & 0xFFFF0000) == 0xE92D0000 and (w & 0x4000):  # STMFD sp!, {... lr}
            best = p
    return best


def main():
    path = sys.argv[1]
    needles = [s.encode() for s in sys.argv[2:]]
    blk = load_block(path)
    words = {}
    for i in range(0, len(blk) - 3, 4):
        words.setdefault(struct.unpack_from('<I', blk, i)[0], []).append(i)

    for nd in needles:
        hits = [m.start() for m in re.finditer(re.escape(nd), blk)]
        print(f'\n=== {nd.decode()}  ({len(hits)} 处) ===')
        for h in hits[:6]:
            va = VA + h
            slots = words.get(va, [])
            refs = []
            for L in slots:
                for C in range(max(0, L - 4095) & ~3, L, 4):
                    w = struct.unpack_from('<I', blk, C)[0]
                    if (w & 0x0FFF0000) == 0x059F0000 and C + 8 + (w & 0xFFF) == L:
                        refs.append(('LDR', C))
                    elif (w & 0x0FFF0000) == 0x028F0000:
                        parts = w & 0xFFF
                        rot = (parts >> 8) * 2
                        imm = parts & 0xFF
                        imm = ((imm >> rot) | (imm << (32 - rot))) & 0xFFFFFFFF if rot else imm
                        if C + 8 + imm == va:
                            refs.append(('ADD', C))
            print(f'  str@块内 0x{h:06x} va=0x{va:08x} 槽={[hex(x) for x in slots]}')
            for kind, C in refs:
                pro = nearest_prologue(blk, C)
                print(f'    {kind} 引用 @0x{C:06x}  函数序言 @0x{pro:06x}' if pro
                      else f'    {kind} 引用 @0x{C:06x}  (未找到序言)')


if __name__ == '__main__':
    main()
