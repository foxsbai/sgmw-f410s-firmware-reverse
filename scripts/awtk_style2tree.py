#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
awtk_style2tree.py —— 把 AWTK 二进制样式表(.bin)还原成可读文本

用法:
    python3 scripts/awtk_style2tree.py <default.bin> [--md out.md]

已验证格式（v1_09/roma/assets/default/raw/styles/default.bin，188 条记录全吃掉）:

  头部 16 字节:
    +0x00 u32 magic = 0xfafbfcfd
    +0x04 u32 0
    +0x08 u32 record_count        (= 188)
    +0x0C u32 data_offset         (= 0x497c，样式数据区起点)

  +0x10 32 字节槽: 默认状态名 ("normal")
  +0x30 32 字节槽: 默认样式名 ("default")

  +0x50 起为条目区，每条 100 字节:
    +0x00 char widget_type[32]
    +0x20 u32  data_offset        指向数据区中的一条记录
    +0x24 char state[32]
    +0x44 char style_name[32]
  本文件共有 187 条完整条目（0x50 → 0x495c）；紧随其后仍有一个 32 字节的
  "window" 类型槽，但没有对应的 offset 字段，原因未明，记为 UNKNOWNS。

  数据区 records[record_count]，每条:
    u32 prop_count
    prop_count × {
        u8  type          (实测三种: 0x06=int, 0x07=uint32/color, 0x0E=string)
        u8  key_len       (含结尾 NUL)
        u16 value_len
        key[key_len]      含结尾 NUL
        value[value_len]
    }
"""

import argparse
import struct
import sys

MAGIC = 0xFAFBFCFD
SLOT = 32


def slot_str(d, off):
    return d[off:off + SLOT].split(b"\x00")[0].decode("utf-8", "replace")


def parse_records(d, start):
    recs = {}
    order = []
    pos = start
    while pos < len(d):
        base = pos
        cnt = struct.unpack("<I", d[pos:pos + 4])[0]
        pos += 4
        props = []
        for _ in range(cnt):
            typ, klen, vlen = d[pos], d[pos + 1], struct.unpack("<H", d[pos + 2:pos + 4])[0]
            pos += 4
            key = d[pos:pos + klen].rstrip(b"\x00").decode("utf-8", "replace")
            pos += klen
            val = d[pos:pos + vlen]
            pos += vlen
            props.append((typ, key, val))
        recs[base] = props
        order.append(base)
    return recs, order, pos


def fmt_value(key, val):
    if val.endswith(b"\x00") and all(32 <= c < 127 for c in val[:-1]) and val[:-1]:
        return "'" + val[:-1].decode("ascii") + "'"
    if len(val) == 4:
        v = struct.unpack("<I", val)[0]
        if "color" in key:
            r, g, b, a = val[0], val[1], val[2], val[3]
            return f"#{r:02X}{g:02X}{b:02X}{a:02X}" if a != 0xFF else f"#{r:02X}{g:02X}{b:02X}"
        f = struct.unpack("<f", val)[0]
        if f == f and 1e-6 < abs(f) < 1e9 and f != int(f):
            return f"{v} (0x{v:08X}) / float={f:g}"
        return f"{v} (0x{v:08X})"
    return val.hex()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binfile")
    ap.add_argument("--md")
    args = ap.parse_args()

    d = open(args.binfile, "rb").read()
    magic, f1, count, data_off = struct.unpack("<IIII", d[:16])
    if magic != MAGIC:
        print(f"警告: magic={magic:#010x}")
    recs, order, end = parse_records(d, data_off)
    print(f"文件        : {args.binfile}")
    print(f"大小        : {len(d)}")
    print(f"magic       : {magic:#010x} ({'OK' if magic == MAGIC else '异常'})")
    print(f"头部        : f1={f1} record_count={count} data_offset={hex(data_off)}")
    print(f"数据区      : {len(recs)} 条记录，解析结束于 {hex(end)} / {hex(len(d))} "
          f"({'完整' if end == len(d) else '有残留'})")
    print(f"默认        : state='{slot_str(d, 0x10)}' style='{slot_str(d, 0x30)}'")
    print()

    entries = []
    pos = 0x50
    while pos + 100 <= data_off:
        t = slot_str(d, pos)
        off = struct.unpack("<I", d[pos + 32:pos + 36])[0]
        st = slot_str(d, pos + 36)
        sty = slot_str(d, pos + 68)
        if not t or off not in recs:
            break
        entries.append((t, st, sty, off))
        pos += 100

    used = {e[3] for e in entries}
    print(f"条目        : {len(entries)} 条，结束于 {hex(pos)}")
    trailing = d[pos:data_off].split(b"\x00")[0].decode("latin-1", "replace")
    print(f"条目后残留  : {len(d[pos:data_off])} 字节，首字符串='{trailing}'")
    print(f"未被引用的记录: {[hex(o) for o in order if o not in used]}")
    print()

    lines = []
    for i, (t, st, sty, off) in enumerate(entries, 1):
        print(f"[{i:03d}] {t}  state={st}  style={sty}  @ {hex(off)}")
        lines.append((i, t, st, sty, off, recs[off]))
        for typ, k, v in recs[off]:
            print(f"        {k:24} = {fmt_value(k, v)}")
    print()
    for o in order:
        if o not in used:
            print(f"[未引用记录] @ {hex(o)}")
            for typ, k, v in recs[o]:
                print(f"        {k:24} = {fmt_value(k, v)}")

    if args.md:
        with open(args.md, "w", encoding="utf-8") as f:
            f.write("# AWTK 样式表还原：`default.bin`\n\n")
            f.write(f"- magic: `{magic:#010x}`，记录数 {count}，数据区 {hex(data_off)}\n")
            f.write(f"- 条目: {len(entries)} 条；未被引用的记录: "
                    f"{', '.join(hex(o) for o in order if o not in used) or '无'}\n\n")
            f.write("| # | 控件类型 | 状态 | 样式名 | 数据偏移 | 属性 |\n")
            f.write("|---:|---|---|---|---|---|\n")
            for i, t, st, sty, off, props in lines:
                p = "<br>".join(f"`{k}` = {fmt_value(k, v)}" for typ, k, v in props)
                f.write(f"| {i} | {t} | {st} | {sty} | {hex(off)} | {p} |\n")
            for o in order:
                if o not in used:
                    f.write("\n## 未引用记录\n\n")
                    f.write(f"`@{hex(o)}`\n\n")
                    for typ, k, v in recs[o]:
                        f.write(f"- `{k}` = {fmt_value(k, v)}\n")
        print(f"\nMarkdown 已写入 {args.md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
