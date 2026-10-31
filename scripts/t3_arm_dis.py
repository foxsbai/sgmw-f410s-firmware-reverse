#!/usr/bin/env python3
"""T3: disassemble a range of the raw ARM32 instrument image.

Image base 0x20000000, file offset == vaddr - base.
Usage: python3 scripts/t3_arm_dis.py <image> <start_off> <end_off> [out_file]
"""
import sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM

BASE = 0x20000000


def main():
    path, start, end = sys.argv[1], int(sys.argv[2], 0), int(sys.argv[3], 0)
    out = sys.argv[4] if len(sys.argv) > 4 else None
    d = open(path, "rb").read()[start:end]
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    md.detail = False
    lines = [f"0x{BASE+i.address:x} (off 0x{i.address:x}):\t{i.mnemonic}\t{i.op_str}"
             for i in md.disasm(d, start)]
    text = "\n".join(lines)
    if out:
        open(out, "w").write(text + "\n")
        print(f"{len(lines)} lines -> {out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
