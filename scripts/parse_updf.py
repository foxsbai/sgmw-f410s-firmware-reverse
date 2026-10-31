#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
parse_updf.py —— 解析仪表盘 UPDF 容器（update.bin）

用法:
    python3 scripts/parse_updf.py <update.bin> [--json out.json]

输出:
    - 头部字段
    - 条目表（name / offset / size / 块魔数 / crc32 / md5）
    - 区间检查：条目是否重叠、是否覆盖到文件尾、空隙统计

格式来源: docs/FINDINGS-roma.md，本脚本用于独立复核。
"""

import argparse
import hashlib
import json
import os
import struct
import zlib

HEADER_MIN = 0x24          # 条目表起始偏移
ENTRY_SIZE = 12
NAME_LEN = 4
TERMINATOR = 0xFFFFFFFF

# 常见块魔数 -> 说明，仅用于打印辅助判断
MAGIC_HINTS = [
    (b"ROMA", "ROMA 打包资源文件系统"),
    (b"BANI", "BANI 块（含图标/位图数据，尾部有 JPEG EOI）"),
    (b"\x89PNG", "PNG"),
    (b"\xff\xd8\xff", "JPEG"),
    (b"\x00\x01\x00\x00\x00", "TrueType/OpenType 字体"),
    (b"ELF\x7f", "ELF"),
    (b"ANDROID!", "Android boot image"),
    (b"\x1f\x8b", "gzip"),
    (b"UBI#", "UBI"),
    (b"hsqs", "squashfs"),
    (b"\x53\xef", "ext2/3/4 superblock? (弱特征)"),
]


def guess_magic(data):
    """返回 (hex, 描述)"""
    for magic, desc in MAGIC_HINTS:
        if data.startswith(magic):
            return data[:8].hex(), desc
    return data[:8].hex(), "未知"


def parse_entries(buf):
    """从 0x24 起解析 12 字节条目，直到 0xFFFFFFFF 或越界。"""
    entries = []
    pos = HEADER_MIN
    while pos + ENTRY_SIZE <= len(buf):
        raw = buf[pos:pos + ENTRY_SIZE]
        name = raw[:NAME_LEN]
        offset, size = struct.unpack("<II", raw[NAME_LEN:])
        if offset == TERMINATOR:
            break
        entries.append({
            "name": name.rstrip(b"\x00").decode("ascii", "replace"),
            "raw_name_hex": name.hex(),
            "table_offset": pos,
            "offset": offset,
            "size": size,
        })
        pos += ENTRY_SIZE
    terminator_offset = pos
    return entries, terminator_offset


def analyze(path, write_json=None):
    st = os.stat(path)
    total = st.st_size
    with open(path, "rb") as f:
        buf = f.read()

    magic = buf[0:4].decode("ascii", "replace")
    version, declared_total, checksum = struct.unpack("<III", buf[4:16])
    hw_string = buf[0x10:0x18]
    word18, word1c, word20 = struct.unpack("<III", buf[0x18:0x24])

    result = {
        "file": os.path.abspath(path),
        "file_size": total,
        "header": {
            "magic": magic,
            "magic_ok": magic == "UPDF",
            "version": version,
            "declared_total": declared_total,
            "declared_total_hex": hex(declared_total),
            "total_matches_file": declared_total == total,
            "checksum_field": hex(checksum),
            "hw_string": hw_string.rstrip(b"\x00").decode("ascii", "replace"),
            "hw_string_hex": hw_string.hex(),
            "word_0x18": hex(word18),
            "word_0x1c": hex(word1c),
            "word_0x20": hex(word20),
        },
        "entries": [],
        "terminator_offset": None,
        "gaps": [],
        "overlaps": [],
    }

    entries, term_offset = parse_entries(buf)
    result["terminator_offset"] = term_offset

    # 按 offset 排序后的覆盖区间
    spans = []
    for e in entries:
        start, size = e["offset"], e["size"]
        end = start + size
        chunk = buf[start:end] if start < total else b""
        e["end"] = end
        e["in_bounds"] = end <= total
        e["block_crc32"] = "%08x" % (zlib.crc32(chunk) & 0xFFFFFFFF)
        e["block_md5"] = hashlib.md5(chunk).hexdigest() if chunk else None
        e["first8_hex"] = chunk[:8].hex()
        e["magic_hex"], e["magic_desc"] = guess_magic(chunk)
        e["head32_hex"] = chunk[:32].hex()
        e["tail8_hex"] = chunk[-8:].hex() if chunk else None
        result["entries"].append(e)
        spans.append((start, end, e["name"]))

    # 空隙: 头部结束 -> 第一个条目; 相邻条目之间; 最后条目 -> 文件尾
    spans_sorted = sorted(spans)
    cursor = term_offset  # 条目表实际结束位置（终止符所在处）
    for start, end, name in spans_sorted:
        if start > cursor:
            result["gaps"].append({
                "from": cursor, "to": start, "size": start - cursor,
                "before": name,
                "all_zero": all(b == 0 for b in buf[cursor:start]),
                "all_ff": all(b == 0xFF for b in buf[cursor:start]),
                "crc32": "%08x" % (zlib.crc32(buf[cursor:start]) & 0xFFFFFFFF),
                "sample_hex": buf[cursor:min(cursor + 32, start)].hex(),
            })
        elif start < cursor:
            result["overlaps"].append({
                "name": name, "start": start, "cursor": cursor,
                "overlap_bytes": cursor - start,
            })
        cursor = max(cursor, end)
    if cursor < total:
        result["gaps"].append({
            "from": cursor, "to": total, "size": total - cursor,
            "before": "<EOF>",
            "all_zero": all(b == 0 for b in buf[cursor:total]),
            "all_ff": all(b == 0xFF for b in buf[cursor:total]),
            "crc32": "%08x" % (zlib.crc32(buf[cursor:]) & 0xFFFFFFFF),
            "sample_hex": buf[cursor:min(cursor + 32, total)].hex(),
        })

    # 打印
    h = result["header"]
    print(f"文件      : {result['file']}")
    print(f"大小      : {total} ({hex(total)})")
    print(f"magic     : {h['magic']}  ok={h['magic_ok']}")
    print(f"version   : {h['version']}")
    print(f"total     : {h['declared_total_hex']}  与文件一致={h['total_matches_file']}")
    print(f"checksum  : {h['checksum_field']}")
    print(f"hw_string : {h['hw_string']!r}  hex={h['hw_string_hex']}")
    print(f"0x18/1c/20: {h['word_0x18']} / {h['word_0x1c']} / {h['word_0x20']}")
    print(f"条目表    : {len(entries)} 条, 结束于 {hex(term_offset)}")
    print()
    print(f"{'name':6} {'offset':>10} {'size':>10} {'end':>10} {'crc32':>10} {'md5':8}  magic")
    for e in result["entries"]:
        print(f"{e['name']:6} {hex(e['offset']):>10} {hex(e['size']):>10} "
              f"{hex(e['end']):>10} {e['block_crc32']:>10} {e['block_md5'][:8]}  "
              f"{e['magic_hex']} {e['magic_desc']}")
    print()
    if result["gaps"]:
        print("空隙:")
        for g in result["gaps"]:
            print(f"  {hex(g['from'])}-{hex(g['to'])} size={g['size']} "
                  f"(before={g['before']}) all_zero={g['all_zero']} "
                  f"all_ff={g['all_ff']} crc32={g['crc32']} sample={g['sample_hex']}")
    else:
        print("空隙: 无")
    if result["overlaps"]:
        print("重叠: !!")
        for o in result["overlaps"]:
            print(f"  {o}")
    else:
        print("重叠: 无")

    if write_json:
        with open(write_json, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\nJSON 已写入 {write_json}")
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binfile")
    ap.add_argument("--json", dest="jsonout", default=None)
    args = ap.parse_args()
    analyze(args.binfile, args.jsonout)


if __name__ == "__main__":
    main()
