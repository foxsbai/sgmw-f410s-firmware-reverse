#!/usr/bin/env python3
"""T1: locate ADRP+ADD xrefs to a .rodata string in an AArch64 ELF.

Usage:
  python3 scripts/vhal_theme_xref.py <elf> <string> [--disasm OUT]

Read-only. Prints section layout, string offset/vaddr, xref addresses,
candidate function starts (nearest preceding x29/x30 stack-frame prologue),
and optionally disassembles the candidate function to OUT.
"""
import struct
import sys
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN

PROLOGUE_MNEMONICS = {"stp", "sub"}


def parse_elf(path):
    data = open(path, "rb").read()
    if data[:4] != b"\x7fELF" or data[4] != 2 or data[5] != 1:
        raise SystemExit("not ELF64 little-endian")
    e_shoff = struct.unpack_from("<Q", data, 0x28)[0]
    e_shentsize = struct.unpack_from("<H", data, 0x3A)[0]
    e_shnum = struct.unpack_from("<H", data, 0x3C)[0]
    e_shstrndx = struct.unpack_from("<H", data, 0x3E)[0]
    secs = []
    for i in range(e_shnum):
        off = e_shoff + i * e_shentsize
        sh_name, sh_type = struct.unpack_from("<II", data, off)
        sh_flags, sh_addr, sh_offset, sh_size = struct.unpack_from("<QQQQ", data, off + 8)
        secs.append({"name_off": sh_name, "type": sh_type, "flags": sh_flags,
                     "addr": sh_addr, "offset": sh_offset, "size": sh_size})
    strtab = secs[e_shstrndx]
    strdata = data[strtab["offset"]:strtab["offset"] + strtab["size"]]
    for s in secs:
        end = strdata.find(b"\0", s["name_off"])
        s["name"] = strdata[s["name_off"]:end].decode("latin1")
    return data, secs


def find_section(secs, name):
    for s in secs:
        if s["name"] == name:
            return s
    raise SystemExit(f"section {name} not found")


def scan_xrefs(data, text, target, window=0x80):
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    code = data[text["offset"]:text["offset"] + text["size"]]
    page_by_reg = {}
    hits = []
    for insn in md.disasm(code, text["addr"]):
        if insn.mnemonic == "adrp" and len(insn.operands) == 2:
            rd = insn.operands[0].reg
            page_by_reg[rd] = (insn.address, insn.operands[1].imm)
        elif insn.mnemonic == "add" and len(insn.operands) == 3:
            dst, src, imm = insn.operands
            if imm.type == 2 and src.reg in page_by_reg:  # ARM64_OP_IMM == 2
                page = page_by_reg[src.reg][1]
                tgt = page + imm.imm
                if abs(tgt - target) <= window:
                    hits.append((insn.address, tgt, page_by_reg[src.reg][0]))
    return hits


def is_prologue(insn):
    # Any stp with pre-indexed, negative SP writeback, e.g.
    #   stp x29, x30, [sp, #-0x10]!
    #   stp x28, x27, [sp, #-0x60]!   (x29/x30 saved later in the frame)
    # SP == ARM64_REG_SP == 5, ARM64_OP_MEM == 3
    if insn.mnemonic == "stp" and len(insn.operands) >= 3:
        mem = insn.operands[-1]
        if mem.type == 3 and mem.mem.base == 5 and mem.mem.disp < 0:
            return True
    # sub sp, sp, #imm  (frame reservation; paired with a following stp x29,x30)
    if insn.mnemonic == "sub" and len(insn.operands) == 3:
        if (insn.operands[0].reg == 5 and insn.operands[1].reg == 5 and
                insn.operands[2].type == 2):
            return True
    return False


def disasm_function(data, text, start, stop, out_path):
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    md.detail = False
    code = data[text["offset"]:text["offset"] + text["size"]]
    with open(out_path, "w") as f:
        for insn in md.disasm(code, text["addr"]):
            if insn.address < start:
                continue
            if insn.address >= stop:
                break
            f.write(f"0x{insn.address:x}:\t{insn.mnemonic}\t{insn.op_str}\n")


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    path, needle = sys.argv[1], sys.argv[2].encode()
    data, secs = parse_elf(path)
    print("sections:")
    for s in secs:
        if s["name"] in (".text", ".rodata", ".data.rel.ro", ".plt", ".got", ".dynsym", ".dynstr", ".rela.dyn"):
            print(f"  {s['name']:<12} vaddr=0x{s['addr']:x} off=0x{s['offset']:x} size=0x{s['size']:x}")
    off = data.find(needle)
    if off < 0:
        raise SystemExit("string not found")
    owner = next((s for s in secs if s["offset"] <= off < s["offset"] + s["size"]), None)
    vaddr = owner["addr"] + (off - owner["offset"])
    print(f"\nstring: {needle.decode(errors='replace')}")
    print(f"  file_off=0x{off:x}  section={owner['name']}  vaddr=0x{vaddr:x}")
    text = find_section(secs, ".text")
    hits = scan_xrefs(data, text, vaddr)
    print(f"\nxrefs in .text (within +-0x80): {len(hits)}")
    for addr, tgt, adrp in hits:
        print(f"  insn=0x{addr:x}  target=0x{tgt:x}  (adrp@0x{adrp:x})")
    if not hits:
        return
    exact = [h[0] for h in hits if h[1] == vaddr]
    first = min(exact) if exact else min(h[0] for h in hits)
    md = Cs(CS_ARCH_ARM64, CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    code = data[text["offset"]:text["offset"] + text["size"]]
    insns = list(md.disasm(code, text["addr"]))
    # Walk back from the first exact xref to the previous function terminator
    # (ret / udf padding).  Intra-function `b` tail-merges are common, so a
    # plain `b` is not a boundary; "nearest prologue" alone lands mid-function
    # because one function can contain several stack adjustments.
    idx = max(i for i, ins in enumerate(insns) if ins.address <= first)
    while idx > 0 and insns[idx - 1].mnemonic not in ("ret", "udf"):
        idx -= 1
    start = insns[idx].address
    after = [i.address for i in insns
             if is_prologue(i) and i.address > first]
    stop = after[0] if after else text["addr"] + text["size"]
    print(f"\ncandidate function: 0x{start:x} .. 0x{stop:x} (size 0x{stop-start:x})")
    print(f"  start = first insn after previous ret/udf: 0x{start:x}")
    if "--disasm" in sys.argv:
        out = sys.argv[sys.argv.index("--disasm") + 1]
        disasm_function(data, text, start, stop, out)
        print(f"  disassembly written to {out}")


if __name__ == "__main__":
    main()
