#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
classify_roma.py —— 对已解出的 ROMA 资源目录做全量分类清点

用法:
    python3 scripts/classify_roma.py <roma_dir> [--md out.md] [--csv out.csv]

输出:
    1. 按目录 / 扩展名 / 真实文件类型 的统计
    2. 按功能前缀（ADAS_ / Charging / EngyFlw / Popups / ui / fonts ...）分组
    3. 全量文件清单（含 PNG/JPEG 尺寸、TTF 家族名等可读元信息）
"""

import argparse
import os
import struct
import sys
from collections import Counter, defaultdict


def sniff(path):
    with open(path, "rb") as f:
        head = f.read(32)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if head.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "WAV"
    if head.startswith(b"OTTO"):
        return "OTF"
    if head.startswith(b"ttcf"):
        return "TTC"
    if head.startswith(b"\x00\x01\x00\x00") or head.startswith(b"true"):
        return "TTF"
    if head.startswith(b"#!"):
        return "SCRIPT"
    if head.startswith(b"<"):
        return "XML/HTML"
    if head.startswith(b"{") or head.startswith(b"["):
        return "JSON"
    if head.startswith(b"\x12\x12\x22\x11"):
        return "AWTK-UI-BIN"
    if head.startswith(b"\xfd\xfc\xfb\xfa"):
        return "AWTK-STYLE-BIN"
    if head and all(9 <= c < 127 or c in (10, 13) for c in head):
        return "TEXT"
    return "BIN/OTHER"


def png_size(path):
    try:
        with open(path, "rb") as f:
            d = f.read(33)
        if d[:8] == b"\x89PNG\r\n\x1a\n" and d[12:16] == b"IHDR":
            w, h = struct.unpack(">II", d[16:24])
            return w, h
    except Exception:
        pass
    return None


def jpeg_size(path):
    try:
        d = open(path, "rb").read()
        i = 2
        while i < len(d) - 9:
            if d[i] != 0xFF:
                i += 1
                continue
            m = d[i + 1]
            if m in (0xC0, 0xC1, 0xC2, 0xC3):
                h, w = struct.unpack(">HH", d[i + 5:i + 9])
                return w, h
            if m in (0xD8, 0xD9) or 0xD0 <= m <= 0xD7:
                i += 2
                continue
            ln = struct.unpack(">H", d[i + 2:i + 4])[0]
            i += 2 + ln
    except Exception:
        pass
    return None


def ttf_family(path):
    """只读 name 表里最简的 family 记录（platform 3, nameID 1）。"""
    try:
        d = open(path, "rb").read()
        if d[:4] == b"ttcf":
            off = struct.unpack(">I", d[12:16])[0]
            num = struct.unpack(">H", d[off + 4:off + 6])[0]
        else:
            num = struct.unpack(">H", d[4:6])[0]
        tables = {}
        base = 12
        for i in range(num):
            tag, _, toff, tlen = struct.unpack(">4sIII", d[base + i * 16:base + i * 16 + 16])
            tables[tag] = (toff, tlen)
        if b"name" not in tables:
            return None
        noff, _ = tables[b"name"]
        count, str_off = struct.unpack(">HH", d[noff + 2:noff + 6])
        best = None
        for i in range(count):
            p = noff + 6 + i * 12
            pid, eid, lid, nid, ln, off = struct.unpack(">HHHHHH", d[p:p + 12])
            if nid != 1:
                continue
            s = d[noff + str_off + off:noff + str_off + off + ln]
            try:
                txt = s.decode("utf-16-be") if pid == 3 else s.decode("latin1")
            except Exception:
                continue
            if pid == 3:
                return txt
            best = best or txt
        return best
    except Exception:
        return None


def func_group(rel):
    name = os.path.basename(rel)
    low = name.lower()
    if rel.startswith("audio"):
        return "audio"
    if "/raw/fonts/" in rel:
        return "fonts"
    if "/raw/styles/" in rel:
        return "styles"
    if "/raw/ui/" in rel:
        return "ui"
    if "/raw/images/" in rel:
        if low.startswith("adas_"):
            return "images/ADAS"
        if low.startswith("charging"):
            return "images/Charging"
        if low.startswith("engyflw"):
            return "images/EnergyFlow"
        if low.startswith("popups"):
            return "images/Popups"
        if low.endswith("_mini.png") or low.endswith("_mini.jpg"):
            return "images/mini"
        if "bat" in low or "battery" in low:
            return "images/Battery"
        if "warning" in low or "alarm" in low:
            return "images/Warning"
        return "images/Other"
    return "root/other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("romadir")
    ap.add_argument("--md")
    ap.add_argument("--csv")
    args = ap.parse_args()

    root = args.romadir
    rows = []
    for dirpath, _, files in os.walk(root):
        for n in files:
            full = os.path.join(dirpath, n)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            st = os.stat(full)
            kind = sniff(full)
            meta = ""
            if kind == "PNG":
                wh = png_size(full)
                meta = f"{wh[0]}x{wh[1]}" if wh else ""
            elif kind == "JPEG":
                wh = jpeg_size(full)
                meta = f"{wh[0]}x{wh[1]}" if wh else ""
            elif kind in ("TTF", "OTF", "TTC"):
                meta = ttf_family(full) or ""
            rows.append({"path": rel, "size": st.st_size, "kind": kind, "meta": meta,
                         "group": func_group(rel)})
    rows.sort(key=lambda r: r["path"])

    by_group = defaultdict(list)
    for r in rows:
        by_group[r["group"]].append(r)

    lines = []
    A = lines.append
    A(f"# ROMA 资源全量清点：`{os.path.abspath(root)}`\n")
    A(f"- 文件总数：**{len(rows)}**")
    A(f"- 数据总量：**{sum(r['size'] for r in rows)} 字节** "
      f"（{sum(r['size'] for r in rows)/1024/1024:.2f} MB）\n")
    A("## 1. 按真实文件类型\n")
    kc = Counter(r["kind"] for r in rows)
    A("| 类型 | 数量 | 字节数 |\n|---|---:|---:|")
    for k, c in kc.most_common():
        b = sum(r["size"] for r in rows if r["kind"] == k)
        A(f"| {k} | {c} | {b} |")
    A("")
    A("## 2. 按功能分组\n")
    A("| 分组 | 数量 | 字节数 |\n|---|---:|---:|")
    for g in sorted(by_group):
        gs = by_group[g]
        A(f"| {g} | {len(gs)} | {sum(r['size'] for r in gs)} |")
    A("")
    A("## 3. 按目录\n")
    dc = Counter("/".join(r["path"].split("/")[:4]) for r in rows)
    A("| 目录 | 数量 |\n|---|---:|")
    for k, c in dc.most_common():
        A(f"| {k} | {c} |")
    A("")
    A("## 4. 全量文件清单\n")
    A("| # | 分组 | 类型 | 尺寸/字体名 | 大小 | 路径 |\n|---:|---|---|---|---:|---|")
    for i, r in enumerate(rows, 1):
        A(f"| {i} | {r['group']} | {r['kind']} | {r['meta']} | {r['size']} | `{r['path']}` |")

    text = "\n".join(lines) + "\n"
    if args.md:
        open(args.md, "w", encoding="utf-8").write(text)
    if args.csv:
        with open(args.csv, "w", encoding="utf-8") as f:
            f.write("idx,group,kind,meta,size,path\n")
            for i, r in enumerate(rows, 1):
                f.write(f'{i},{r["group"]},{r["kind"]},{r["meta"]},{r["size"]},"{r["path"]}"\n')
    print(text[:4000])
    print(f"\n[共 {len(rows)} 文件] 明细已写入 {args.md or '(未指定 --md)'}")


if __name__ == "__main__":
    sys.exit(main())
