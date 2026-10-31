#!/usr/bin/env python3
"""T3: string / literal-pool xref scanner for the AMT630HV100 raw ARM32 image.

The instrument main firmware block is a raw ARM image (no ELF).  Its load
address was determined empirically: an in-image literal pool holds
`0x20284dac`, i.e. IMAGE_BASE 0x20000000 + file offset 0x284dac, so
`file offset == vaddr - IMAGE_BASE` for the whole block.

For each requested string offset, find the literal-pool slot holding
IMAGE_BASE+offset, then the ARM `ldr rX, [pc, #imm]` that reads that slot.

Usage:
  python3 scripts/t3_arm_xref.py <image> --str 0x284dac[,0x...] [--win 0x200]
"""
import struct
import sys

IMAGE_BASE = 0x20000000


def find_literals(d, value):
    """Offsets of 4-byte-aligned slots holding `value`."""
    raw = struct.pack("<I", value)
    out = []
    i = d.find(raw)
    while i >= 0:
        if i % 4 == 0:
            out.append(i)
        i = d.find(raw, i + 1)
    return out


def find_ldr_users(d, lit_off, win=0x200):
    """ARM `ldr rX, [pc, #imm]` (E59Fxxxx) that reads slot at lit_off."""
    hits = []
    lo = max(0, lit_off - 8 - 0xffc)
    hi = lit_off - 8
    for ua in range(lo & ~3, hi + 1, 4):
        if ua + 4 > len(d):
            break
        w = struct.unpack_from("<I", d, ua)[0]
        if (w & 0x0fff0000) == 0x059f0000:  # ldr rX,[pc,#imm]
            if ua + 8 + (w & 0xfff) == lit_off:
                hits.append(ua)
    return hits


def find_func_start(d, addr, limit=0x800):
    """Nearest preceding `push {..., lr}` (E92D4xxx) within limit bytes."""
    i = addr & ~3
    steps = limit // 4
    while i > 0 and steps:
        w = struct.unpack_from("<I", d, i)[0]
        if (w & 0xffff0000) == 0xe92d0000 and (w & 0x4000):
            return i
        i -= 4
        steps -= 1
    return None


def main():
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    d = open(args[0], "rb").read()
    offs = []
    if "--str" in args:
        offs += [int(x, 0) for x in args[args.index("--str") + 1].split(",")]
    for o in offs:
        value = IMAGE_BASE + o
        lits = find_literals(d, value)
        print(f"\n== string file_off 0x{o:x} -> ptr 0x{value:x}: {len(lits)} literal slot(s)")
        for lo in lits:
            users = find_ldr_users(d, lo)
            print(f"   slot@0x{lo:x}  users={len(users)}")
            for ua in users:
                fs = find_func_start(d, ua)
                print(f"      ldr@0x{ua:x}  func_start={hex(fs) if fs is not None else '?'}"
                      f"  vaddr=0x{IMAGE_BASE+ua:x}")


if __name__ == "__main__":
    main()
