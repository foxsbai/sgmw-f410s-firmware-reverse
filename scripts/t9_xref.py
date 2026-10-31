#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t9_xref.py —— 在 update.bin 主固件块里找"指向字符串区"的位置无关引用

块内偏移 r <-> vaddr 0x20000000+r <-> 文件 0x40000+r

扫四种 ARM 位置无关寻址：
  1. ADD/SUB Rd, pc, #imm      (0xE28Fxxxx / 0xE24Fxxxx)
  2. LDR  Rd, [pc, #imm]       (0xE59Fxxxx) —— 检查字面量池里的值
  3. MOVW + MOVT 组合          (0xE30xxxxx / 0xE34xxxxx)
  4. 任意 4 字节对齐的"裸指针"字，值落在字符串区

用法: python3 scripts/t9_xref.py <update.bin> [--win lo,hi] [--out log]
"""
import sys, os, struct, argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLKVA = 0x20000000


def load(path):
    with open(path, 'rb') as f:
        data = f.read()
    blk_off = struct.unpack_from('<I', data, 0x1c)[0]
    blk_size = struct.unpack_from('<I', data, 0x20)[0]
    return data, blk_off, blk_size


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('binfile')
    ap.add_argument('--win', default='0x2230000,0x2290000')
    ap.add_argument('--out', default=None)
    a = ap.parse_args()

    data, blk_off, blk_size = load(a.binfile)
    blk = data[blk_off:blk_off + blk_size]
    lo, hi = [int(x, 16) for x in a.win.split(',')]
    print(f"块 0x{blk_off:x} 大小 {blk_size}  字符串区 vaddr [0x{lo:x},0x{hi:x})")
    print(f"  对应块内偏移 [0x{lo-BLKVA:x},0x{hi-BLKVA:x})")

    lines = []
    def emit(s):
        lines.append(s)

    def inwin(v):
        return lo <= v < hi

    def word(off):
        if 0 <= off <= len(blk) - 4:
            return struct.unpack_from('<I', blk, off)[0]
        return None

    hits = {'adr': [], 'ldr': [], 'movw': [], 'ptr': []}
    # 裸指针（字面量池）
    for r in range(0, len(blk) - 3, 4):
        w = struct.unpack_from('<I', blk, r)[0]
        if inwin(w):
            hits['ptr'].append((r, w))

    # 逐 4 字节扫指令编码
    movt_by_rd = {}
    words = [struct.unpack_from('<I', blk, r)[0] for r in range(0, len(blk) - 3, 4)]
    for idx, w in enumerate(words):
        r = idx * 4
        va = BLKVA + r
        op = w & 0x0FFF0000                        # 屏蔽 Rd（bit15-12）
        if op in (0x028F0000, 0x024F0000):          # ADD/SUB Rd, pc, #imm
            imm = w & 0xFFF
            rd = (w >> 12) & 0xF
            tgt = (va + 8 + imm) if op == 0x028F0000 else (va + 8 - imm)
            if inwin(tgt):
                hits['adr'].append((r, w, va, rd, tgt, 'ADD' if op == 0x028F0000 else 'SUB'))
        elif op == 0x059F0000:                       # LDR Rd,[pc,#imm]
            imm = w & 0xFFF
            rd = (w >> 12) & 0xF
            lit_va = va + 8 + imm
            lit_off = lit_va - BLKVA
            v = word(lit_off)
            if v is not None and inwin(v):
                hits['ldr'].append((r, w, va, rd, lit_va, v))
        elif (w & 0x0FF00000) == 0x03000000:         # MOVW Rd,#imm16
            rd = (w >> 12) & 0xF
            val = (((w >> 16) & 0xF) << 12) | (w & 0xFFF)
            movt_by_rd.setdefault(rd, []).append((r, val))
        elif (w & 0x0FF00000) == 0x03400000:         # MOVT Rd,#imm16
            rd = (w >> 12) & 0xF
            val = (((w >> 16) & 0xF) << 12) | (w & 0xFFF)
            for r0, lo16 in movt_by_rd.get(rd, []):
                if abs(r - r0) <= 0x40:
                    full = (val << 16) | lo16
                    if inwin(full):
                        hits['movw'].append((r0, r, rd, full))

    def dump(name, rows, fmt):
        emit(f"\n=== {name}: {len(rows)} ===")
        for x in rows:
            emit(fmt(x))

    print(f"\n裸指针字({len(hits['ptr'])}):")
    for r, w in hits['ptr'][:60]:
        print(f"  blk 0x{r:07x}  va 0x{BLKVA+r:08x} -> 0x{w:08x} (str off 0x{w-BLKVA:x})")
    dump('adr', hits['adr'], lambda x: f"  blk 0x{x[0]:07x}  0x{x[1]:08x}  {x[5]} r{x[3]}, pc -> 0x{x[4]:08x}")
    print(f"\nLDR[pc] 指向字符串区: {len(hits['ldr'])}")
    for r, w, va, rd, lit_va, v in hits['ldr'][:60]:
        print(f"  blk 0x{r:07x} 0x{w:08x} r{rd} lit=0x{lit_va:08x} -> 0x{v:08x} (str 0x{v-BLKVA:x})")
    print(f"\nMOVW/MOVT 指向字符串区: {len(hits['movw'])}")
    for r0, r1, rd, full in hits['movw'][:40]:
        print(f"  blk 0x{r0:07x}/0x{r1:07x} r{rd} -> 0x{full:08x} (str 0x{full-BLKVA:x})")

    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        with open(a.out, 'w') as f:
            f.write('\n'.join(lines) + '\n')
        print(f"\n明细 -> {a.out}")


if __name__ == '__main__':
    main()
