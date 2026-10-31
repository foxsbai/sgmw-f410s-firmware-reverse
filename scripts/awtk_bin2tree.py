#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
awtk_bin2tree.py —— 把 AWTK 二进制 UI 描述(.bin)还原成树状文本

用法:
    python3 scripts/awtk_bin2tree.py <xxx.bin> [--json out.json] [--max-depth N]

推导出的格式（依据 v1_09/roma/assets/default/raw/ui/*.bin 逆向，已对齐验证）:
    u32  magic = 0x11221212
    widget :=
        char type[32]           控件类型，NUL 补齐
        u32 x, y, w, h          布局（像素；布局型控件可能为 0）
        (key\\0 value\\0)*      属性对
        "\\0"                   属性表结束
        widget*                子控件
        "\\0"                  子控件表结束（单字节空类型）
    文件顶层即 1 个根控件。
"""

import argparse
import json
import struct
import sys

MAGIC = 0x11221212
TYPE_SLOT = 32


def parse_widgets(data, pos, depth, max_depth=None):
    nodes = []
    while True:
        if pos >= len(data):
            return pos, nodes
        if data[pos] == 0:
            return pos + 1, nodes
        if pos + TYPE_SLOT + 16 > len(data):
            raise ValueError(f"截断: 类型槽 @{pos:#x}")
        t = data[pos:pos + TYPE_SLOT].split(b"\x00")[0].decode("utf-8", "replace")
        x, y, w, h = struct.unpack("<IIII", data[pos + TYPE_SLOT:pos + TYPE_SLOT + 16])
        pos += TYPE_SLOT + 16
        props = []
        while True:
            j = data.find(b"\x00", pos)
            if j < 0:
                raise ValueError("属性键未终止")
            k = data[pos:j].decode("utf-8", "replace")
            pos = j + 1
            if k == "":
                break
            j = data.find(b"\x00", pos)
            if j < 0:
                raise ValueError("属性值未终止")
            v = data[pos:j].decode("utf-8", "replace")
            pos = j + 1
            props.append((k, v))
        child = []
        if max_depth is None or depth < max_depth:
            pos, child = parse_widgets(data, pos, depth + 1, max_depth)
        else:
            pos, _ = skip_widget_tree(data, pos, depth)
        nodes.append({
            "type": t, "x": x, "y": y, "w": w, "h": h,
            "props": props, "children": child,
        })


def skip_widget_tree(data, pos, depth):
    """深拷贝式跳过（仅用于 max_depth 截断）。"""
    _, nodes = parse_widgets(data, pos, depth, None)
    # 无法知道结束位置；保守返回原文尾部
    return len(data), nodes


def render(nodes, indent=0):
    lines = []
    pad = "  " * indent
    for n in nodes:
        lines.append(f"{pad}<{n['type']} x={n['x']} y={n['y']} w={n['w']} h={n['h']}>")
        for k, v in n["props"]:
            lines.append(f"{pad}  {k} = {v}")
        lines.extend(render(n["children"], indent + 1))
        lines.append(f"{pad}</{n['type']}>")
    return lines


def count_widgets(nodes):
    return sum(1 + count_widgets(n["children"]) for n in nodes)


def collect_refs(nodes):
    """收集控件引用的资源名（image / bg_image / fg_image 等）。"""
    refs = {}
    for n in nodes:
        for k, v in n["props"]:
            if k == "image" or k.endswith("_image"):
                refs.setdefault(v, []).append(n["type"])
        sub = collect_refs(n["children"])
        for k, v in sub.items():
            refs.setdefault(k, []).extend(v)
    return refs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binfile")
    ap.add_argument("--json", dest="jsonout")
    ap.add_argument("--max-depth", type=int, default=None)
    args = ap.parse_args()

    data = open(args.binfile, "rb").read()
    if len(data) < 4:
        print("文件过短")
        return 1
    magic = struct.unpack("<I", data[:4])[0]
    if magic != MAGIC:
        print(f"警告: magic={magic:#010x}，预期 {MAGIC:#010x}")
    pos, nodes = parse_widgets(data, 4, 0, args.max_depth)
    total = count_widgets(nodes)
    print(f"文件     : {args.binfile}")
    print(f"大小     : {len(data)}")
    print(f"magic    : {magic:#010x} ({'OK' if magic == MAGIC else '异常'})")
    print(f"消耗字节 : {pos} / {len(data)}  ({'完整' if pos == len(data) else '有残留'})")
    print(f"根控件   : {len(nodes)}   控件总数: {total}")
    print()
    print("\n".join(render(nodes)))

    if args.jsonout:
        with open(args.jsonout, "w", encoding="utf-8") as f:
            json.dump(nodes, f, ensure_ascii=False, indent=2)
        print(f"\nJSON 已写入 {args.jsonout}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
