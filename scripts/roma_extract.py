#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
roma_extract.py —— 从 UPDF(update.bin) 中定位并提取 ROMA 资源文件系统

用法:
    python3 scripts/roma_extract.py <update.bin> --list
    python3 scripts/roma_extract.py <update.bin> --extract extracted/instrument/v1_09/roma
    python3 scripts/roma_extract.py <update.bin> --dump-header logs/roma.json

ROMA 格式（依据 docs/FINDINGS-roma.md，本脚本独立复核）:
    +0x00 4  magic "ROMA"
    +0x04 4  file_count (u32 LE)
    +0x08 4  total_size (u32 LE，等于 ROMA 块大小)
    +0x0C 4  crc/checksum (u32 LE，算法待定)
    +0x10    文件表，每条 72 字节:
                +0x00 64 路径 UTF-8, 0x00 补齐
                +0x40 4  offset (u32 LE, 相对 ROMA 起点)
                +0x44 4  size   (u32 LE)
    数据区从 16 + 72*count 开始。
"""

import argparse
import hashlib
import json
import os
import struct
import zlib

UPDF_ENTRY_TABLE = 0x24
UPDF_ENTRY_SIZE = 12
ROMA_MAGIC = b"ROMA"
ROMA_HDR_SIZE = 16
ROMA_ENTRY_SIZE = 72
ROMA_NAME_LEN = 64


def find_roma_offsets(data):
    """扫描 UPDF 条目表，返回所有 ROMA 块的 (offset, size)。"""
    found = []
    pos = UPDF_ENTRY_TABLE
    while pos + UPDF_ENTRY_SIZE <= len(data):
        name, off, size = struct.unpack("<4sII", data[pos:pos + UPDF_ENTRY_SIZE])
        if off == 0xFFFFFFFF:
            break
        if name.rstrip(b"\x00") == ROMA_MAGIC:
            found.append((off, size))
        pos += UPDF_ENTRY_SIZE
    return found


def parse_roma(data, roma_off, roma_size):
    """解析 ROMA 头 + 文件表，返回 (info, entries)。"""
    if data[roma_off:roma_off + 4] != ROMA_MAGIC:
        raise ValueError(f"no ROMA magic at {hex(roma_off)}")
    magic, count, declared_size, crc = struct.unpack("<4sIII", data[roma_off:roma_off + ROMA_HDR_SIZE])
    table_end = ROMA_HDR_SIZE + count * ROMA_ENTRY_SIZE

    entries = []
    for i in range(count):
        p = roma_off + ROMA_HDR_SIZE + i * ROMA_ENTRY_SIZE
        raw_name = data[p:p + ROMA_NAME_LEN]
        path = raw_name.rstrip(b"\x00").decode("utf-8", "replace")
        off, size = struct.unpack("<II", data[p + ROMA_NAME_LEN:p + ROMA_NAME_LEN + 8])
        entries.append({"index": i, "path": path, "offset": off, "size": size})

    info = {
        "roma_offset_in_file": roma_off,
        "roma_size": roma_size,
        "magic": magic.decode("ascii"),
        "file_count": count,
        "declared_size": declared_size,
        "declared_size_hex": hex(declared_size),
        "size_matches_entry": declared_size == roma_size,
        "header_crc_field": "%08x" % crc,
        "crc32_of_romadata_after_0x10": "%08x" % (
            zlib.crc32(data[roma_off + ROMA_HDR_SIZE:roma_off + roma_size]) & 0xFFFFFFFF),
        "table_end_rel": table_end,
        "first_data_offset": min((e["offset"] for e in entries), default=None),
        "table_end_equals_first": None,
        "contiguous": None,
        "overlaps": [],
        "trailing_bytes": None,
    }
    if entries:
        info["table_end_equals_first"] = (table_end == info["first_data_offset"])
        # 连续性: 按 offset 排序后，前一条 end 是否等于后一条 start
        ordered = sorted(entries, key=lambda e: e["offset"])
        gaps = []
        cursor = table_end
        for e in ordered:
            if e["offset"] != cursor:
                if e["offset"] > cursor:
                    gaps.append({"from": cursor, "to": e["offset"], "size": e["offset"] - cursor})
                else:
                    info["overlaps"].append({"path": e["path"], "by": cursor - e["offset"]})
            cursor = max(cursor, e["offset"] + e["size"])
        info["contiguous"] = not gaps and not info["overlaps"]
        info["inner_gaps"] = gaps
        info["coverage_end"] = cursor
        info["trailing_bytes"] = roma_size - cursor
    return info, entries


def classify(data, abs_start, size):
    """按扩展名/魔数给一段数据打标签。"""
    chunk = data[abs_start:abs_start + min(size, 16)]
    if chunk.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if chunk.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if chunk.startswith(b"RIFF") and data[abs_start + 8:abs_start + 12] == b"WAVE":
        return "WAV"
    if chunk.startswith(b"\x00\x01\x00\x00\x00") or chunk.startswith(b"OTTO") or chunk.startswith(b"ttcf"):
        return "TTF/OTF"
    return "other:" + chunk[:4].hex()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binfile")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--extract", metavar="DIR")
    ap.add_argument("--dump-header", metavar="JSON")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    with open(args.binfile, "rb") as f:
        data = f.read()

    roma_blocks = find_roma_offsets(data)
    if not roma_blocks:
        print("未找到 ROMA 条目")
        return 1
    if len(roma_blocks) > 1:
        print(f"警告: 找到 {len(roma_blocks)} 个 ROMA 块，使用第一个")
    roma_off, roma_size = roma_blocks[0]
    info, entries = parse_roma(data, roma_off, roma_size)

    print(f"文件        : {os.path.abspath(args.binfile)}")
    print(f"ROMA 位置   : {hex(roma_off)}  size={hex(roma_size)} ({roma_size})")
    print(f"magic       : {info['magic']}")
    print(f"文件数      : {info['file_count']}")
    print(f"声明 size   : {info['declared_size_hex']}  与 UPDF 条目一致={info['size_matches_entry']}")
    print(f"头部 CRC 域 : {info['header_crc_field']}  (0x10 之后数据 crc32={info['crc32_of_romadata_after_0x10']})")
    print(f"文件表结束  : {hex(info['table_end_rel'])}  等于首文件 offset={info['table_end_equals_first']}")
    print(f"数据连续    : {info['contiguous']}  尾部余量={info['trailing_bytes']}")
    if info["inner_gaps"]:
        print(f"内部空隙    : {info['inner_gaps']}")
    if info["overlaps"]:
        print(f"重叠!!      : {info['overlaps'][:5]}")

    # 扩展名统计
    from collections import Counter
    ext_counter = Counter(os.path.splitext(e["path"])[1].lower() for e in entries)
    print("扩展名统计  :", dict(sorted(ext_counter.items(), key=lambda kv: -kv[1])))

    total_data = sum(e["size"] for e in entries)
    print(f"数据总量    : {total_data} ({total_data/1024/1024:.2f} MB)")

    if args.list or args.verbose:
        print()
        print(f"{'idx':>4} {'offset':>10} {'size':>9} {'type':8} path")
        for e in entries:
            abs_start = roma_off + e["offset"]
            t = classify(data, abs_start, e["size"])
            print(f"{e['index']:>4} {hex(e['offset']):>10} {e['size']:>9} {t:8} {e['path']}")

    if args.extract:
        outdir = args.extract
        written = 0
        skipped = 0
        for e in entries:
            rel = e["path"].lstrip("/")
            # 防目录穿越
            safe = os.path.normpath(rel)
            if safe.startswith("..") or os.path.isabs(safe):
                print(f"跳过可疑路径: {e['path']}")
                skipped += 1
                continue
            dst = os.path.join(outdir, safe)
            os.makedirs(os.path.dirname(dst) or outdir, exist_ok=True)
            start = roma_off + e["offset"]
            with open(dst, "wb") as f:
                f.write(data[start:start + e["size"]])
            written += 1
        print(f"\n已导出 {written} 个文件到 {outdir} (跳过 {skipped})")

    if args.dump_header:
        out = dict(info)
        out["entries"] = entries
        with open(args.dump_header, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print(f"JSON 已写入 {args.dump_header}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
