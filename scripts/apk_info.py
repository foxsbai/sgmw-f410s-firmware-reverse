#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 APK 的二进制 AndroidManifest.xml 读取包名/版本号（无需 apktool）。

用法:
  python3 scripts/apk_info.py <apk> [<apk> ...] [--csv out.csv]
"""
import argparse
import csv
import json
import os
import struct
import sys
import zipfile


def parse_string_pool(d, pos):
    # pos 指向 chunk 起始
    typ, hsize, size = struct.unpack_from("<HHI", d, pos)
    count, style_count, flags = struct.unpack_from("<III", d, pos + 8)
    strings_start, styles_start = struct.unpack_from("<II", d, pos + 20)
    utf8 = bool(flags & 0x100)
    offsets = struct.unpack_from("<%dI" % count, d, pos + 28)
    base = pos + strings_start
    out = []
    for off in offsets:
        p = base + off
        if utf8:
            # 先读 u8 长度；高位置 1 表示后续 u16 长度
            n = d[p]
            p += 1
            if n & 0x80:
                n = ((n & 0x7F) << 8) | d[p]
                p += 1
            raw = d[p:p + n]
            # 再跳过 u8 字节长度
            out.append(raw.decode("utf-8", "replace"))
        else:
            n = struct.unpack_from("<H", d, p)[0]
            p += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", d, p)[0]
                p += 2
            out.append(d[p:p + n * 2].decode("utf-16-le", "replace"))
    return out, pos + size


def parse_axml(d):
    if len(d) < 8 or struct.unpack_from("<H", d, 0)[0] != 0x0003:
        return None
    pos = 8
    strings = []
    root = None
    size = len(d)
    while pos + 8 <= size:
        typ, hsize, csize = struct.unpack_from("<HHI", d, pos)
        if csize < 8:
            break
        if typ == 0x0001:
            strings, pos = parse_string_pool(d, pos)
            continue
        if typ == 0x0102:
            # start element
            ns, name = struct.unpack_from("<II", d, pos + 16)
            attr_start, attr_size, attr_count = struct.unpack_from("<HHH", d, pos + 24)
            attrs = {}
            # attributeStart 相对于 attrExt 结构（即 chunk 头之后 16 字节）起算
            ap = pos + 16 + attr_start
            for _ in range(attr_count):
                ans, aname, raw = struct.unpack_from("<III", d, ap)
                tsize, res0, dtype, data = struct.unpack_from("<HBBI", d, ap + 12)
                key = strings[aname] if aname < len(strings) else "?"
                if raw != 0xFFFFFFFF and raw < len(strings):
                    val = strings[raw]
                elif dtype == 0x03 and data < len(strings):
                    val = strings[data]
                elif dtype == 0x12:
                    val = bool(data)
                else:
                    val = data
                attrs.setdefault(key, val)
                ap += attr_size
            if root is None and strings[name] == "manifest":
                root = attrs
                break
        pos += csize
    return root


def read_apk(path):
    try:
        with zipfile.ZipFile(path) as z:
            d = z.read("AndroidManifest.xml")
    except Exception as e:
        return {"path": path, "error": str(e)}
    root = parse_axml(d)
    if root is None:
        return {"path": path, "error": "AndroidManifest.xml 解析失败"}
    return {
        "path": path,
        "package": root.get("package", ""),
        "versionName": root.get("versionName", ""),
        "versionCode": root.get("versionCode", ""),
        "minSdkVersion": root.get("minSdkVersion", ""),
        "targetSdkVersion": root.get("targetSdkVersion", ""),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("apks", nargs="+")
    ap.add_argument("--csv")
    args = ap.parse_args()

    rows = []
    for p in args.apks:
        r = read_apk(p)
        rows.append(r)
        if "error" in r:
            print("%-70s ERROR %s" % (os.path.basename(p), r["error"]))
        else:
            print("%-55s %-40s %-16s %s"
                  % (r["package"][:55], os.path.relpath(p)[:40],
                     r["versionName"], r["versionCode"]))
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as fp:
            w = csv.DictWriter(fp, fieldnames=["path", "package", "versionName",
                                               "versionCode", "minSdkVersion",
                                               "targetSdkVersion", "error"])
            w.writeheader()
            for r in rows:
                w.writerow(r)
        print("CSV 已写: %s" % args.csv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
