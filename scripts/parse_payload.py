#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析 Android A/B OTA 的 payload.bin：头部 + DeltaArchiveManifest。

只读文件，不写 payload。字段编号按 AOSP update_metadata.proto
（Android 9 / payload major_version=2）。

用法:
  python3 scripts/parse_payload.py <payload.bin> [--json out.json]
"""
import argparse
import hashlib
import json
import struct
import sys


def read_varint(buf, pos):
    result = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, pos
        shift += 7
        if shift > 70:
            raise ValueError("varint 过长 @%d" % pos)


def parse_fields(buf):
    """把一段 protobuf 解成 [(field_no, wire_type, value)]；wire=2 的 value 是 bytes。"""
    pos = 0
    out = []
    n = len(buf)
    while pos < n:
        key, pos = read_varint(buf, pos)
        fn, wt = key >> 3, key & 7
        if wt == 0:
            v, pos = read_varint(buf, pos)
        elif wt == 1:
            v = buf[pos:pos + 8]
            pos += 8
        elif wt == 2:
            ln, pos = read_varint(buf, pos)
            v = buf[pos:pos + ln]
            pos += ln
        elif wt == 5:
            v = buf[pos:pos + 4]
            pos += 4
        else:
            raise ValueError("不支持的 wire type %d @%d" % (wt, pos))
        out.append((fn, wt, v))
    return out


def get(fields, no):
    return [v for (f, w, v) in fields if f == no]


def get1(fields, no, default=None):
    vals = get(fields, no)
    return vals[0] if vals else default


# 本包实测：0=原始数据，1=bzip2，8=xz（AOSP 官方枚举里 8 是 DISCARD，
# 但本包 type=8 的块首字节为 FD 37 7A 58 5A，见 docs/PARTITIONS.md §4）
OP_TYPES = {
    0: "REPLACE", 1: "REPLACE_BZ", 2: "MOVE", 3: "BSDIFF",
    4: "SOURCE_COPY", 5: "SOURCE_BSDIFF", 6: "REPLACE_XZ(AOSP)",
    7: "ZERO", 8: "REPLACE_XZ(实测)", 9: "BROTLI_BSDIFF", 10: "PUFFDIFF",
    11: "ZUCCHINI", 12: "LZ4DIFF_BSDIFF", 13: "LZ4DIFF_PUFFDIFF",
}


def parse_partition_info(buf):
    f = parse_fields(buf)
    size = get1(f, 1, 0)
    h = get1(f, 2, b"")
    return {"size": size, "hash": h.hex() if isinstance(h, bytes) else h}


def parse_operation(buf):
    f = parse_fields(buf)
    typ = get1(f, 1, -1)
    op = {
        "type": typ,
        "type_name": OP_TYPES.get(typ, "UNKNOWN_%s" % typ),
        "data_offset": get1(f, 2, 0),
        "data_length": get1(f, 3, 0),
        "dst_length": get1(f, 7, 0),
    }
    sh = get1(f, 8, b"")
    if isinstance(sh, bytes) and sh:
        op["data_sha256"] = sh.hex()
    # dst_extents: field 6, Extent{start_block=1,num_blocks=2}
    dst_blocks = 0
    for ext in get(f, 6):
        ef = parse_fields(ext)
        dst_blocks += get1(ef, 2, 0)
    op["dst_blocks"] = dst_blocks
    return op


def parse_partition(buf):
    f = parse_fields(buf)
    name = get1(f, 1, b"")
    if isinstance(name, bytes):
        name = name.decode("utf-8", "replace")
    p = {
        "name": name,
        "run_postinstall": bool(get1(f, 2, 0)),
        "filesystem_type": (get1(f, 4, b"") or b"").decode("utf-8", "replace")
        if isinstance(get1(f, 4, b""), bytes) else get1(f, 4, ""),
        "operations": [],
    }
    old = get1(f, 6)
    new = get1(f, 7)
    if old is not None:
        p["old_partition_info"] = parse_partition_info(old)
    if new is not None:
        p["new_partition_info"] = parse_partition_info(new)
    for op_buf in get(f, 8):
        p["operations"].append(parse_operation(op_buf))
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("payload")
    ap.add_argument("--json")
    args = ap.parse_args()

    with open(args.payload, "rb") as fp:
        head = fp.read(24)
        magic = head[:4]
        if magic != b"CrAU":
            print("不是 payload.bin（魔数 %r）" % magic, file=sys.stderr)
            return 1
        version = struct.unpack(">Q", head[4:12])[0]
        manifest_size = struct.unpack(">Q", head[12:20])[0]
        meta_sig_size = struct.unpack(">I", head[20:24])[0]
        manifest = fp.read(manifest_size)
        meta_sig = fp.read(meta_sig_size)
        data_start = 24 + manifest_size + meta_sig_size
        file_size = fp.seek(0, 2)

    mf = parse_fields(manifest)
    block_size = get1(mf, 3, 4096)
    minor_version = get1(mf, 12, 0)
    max_ts = get1(mf, 14, 0)
    partitions = [parse_partition(b) for b in get(mf, 13)]

    print("payload.bin: %s" % args.payload)
    print("  大小            : %d (0x%X)" % (file_size, file_size))
    print("  魔数            : %r" % magic)
    print("  major_version   : %d" % version)
    print("  manifest_size   : %d (0x%X)" % (manifest_size, manifest_size))
    print("  meta_signature  : %d 字节" % meta_sig_size)
    print("  数据区起点      : 0x%X" % data_start)
    print("  block_size      : %d" % block_size)
    print("  minor_version   : %d (%s)" % (minor_version, "full" if minor_version == 0 else "delta"))
    print("  max_timestamp   : %d" % max_ts)
    print("  分区数          : %d" % len(partitions))
    print()

    total_ops = 0
    total_data = 0
    summary = []
    for p in partitions:
        ops = p["operations"]
        total_ops += len(ops)
        tsum = 0
        hist = {}
        for op in ops:
            hist[op["type_name"]] = hist.get(op["type_name"], 0) + 1
            tsum += op["data_length"]
        total_data += tsum
        newinfo = p.get("new_partition_info", {})
        print("分区 %-24s 新大小=%d (%.1f MB) 文件系统=%s"
              % (p["name"], newinfo.get("size", 0), newinfo.get("size", 0) / 1048576.0,
                 p["filesystem_type"] or "-"))
        print("    新哈希   : %s" % newinfo.get("hash", ""))
        if p.get("old_partition_info"):
            print("    旧大小   : %d" % p["old_partition_info"].get("size", 0))
        print("    操作数   : %d，数据量 %.1f MB，类型 %s"
              % (len(ops), tsum / 1048576.0, hist))
        summary.append({
            "name": p["name"],
            "new_size": newinfo.get("size", 0),
            "new_hash": newinfo.get("hash", ""),
            "old_size": p.get("old_partition_info", {}).get("size"),
            "filesystem_type": p["filesystem_type"],
            "operations": len(ops),
            "operation_types": hist,
            "data_bytes": tsum,
        })

    print()
    print("合计: %d 个操作，数据量 %.1f MB，数据区可用 %.1f MB"
          % (total_ops, total_data / 1048576.0, (file_size - data_start) / 1048576.0))
    print("数据区占用: %.1f%%" % (100.0 * total_data / (file_size - data_start)))

    if args.json:
        obj = {
            "file": args.payload,
            "file_size": file_size,
            "payload_version": version,
            "manifest_size": manifest_size,
            "metadata_signature_size": meta_sig_size,
            "data_start": data_start,
            "block_size": block_size,
            "minor_version": minor_version,
            "max_timestamp": max_ts,
            "partitions": summary,
        }
        with open(args.json, "w", encoding="utf-8") as fp:
            json.dump(obj, fp, ensure_ascii=False, indent=2)
        print("JSON 已写: %s" % args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
