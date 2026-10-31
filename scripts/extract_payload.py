#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 DeltaArchiveManifest 重建 Android A/B OTA 的分区镜像。

支持操作类型（按实测语义，本包与 AOSP 枚举有差异，见 docs/PARTITIONS.md）:
  0  REPLACE       原始数据
  1  REPLACE_BZ    bzip2
  8  REPLACE_XZ    xz   ← 本包实测为 xz，AOSP 枚举里 8 是 DISCARD
  7  ZERO / 其他   视为补零

用法:
  python3 scripts/extract_payload.py <payload.bin> --outdir <dir> [--partitions a,b]
会校验分区镜像的 sha256 是否等于 manifest 里的 new_partition_info.hash。
"""
import argparse
import bz2
import hashlib
import json
import lzma
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import parse_payload as pp  # noqa: E402


def xz_decompress(blob):
    """支持拼接的多段 xz 流。"""
    out = []
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    data = blob
    while True:
        out.append(dec.decompress(data))
        if not dec.eof:
            raise ValueError("xz 流不完整")
        data = dec.unused_data
        if not data:
            break
        dec = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    return b"".join(out)


def decompress(op_type, blob):
    if op_type == 0:
        return blob
    if op_type == 1:
        return bz2.decompress(blob)
    if op_type == 8:
        return xz_decompress(blob)
    return b""  # ZERO / DISCARD：无数据


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("payload")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--partitions", help="逗号分隔，默认全部")
    ap.add_argument("--json")
    args = ap.parse_args()

    with open(args.payload, "rb") as fp:
        head = fp.read(24)
        if head[:4] != b"CrAU":
            print("不是 payload.bin", file=sys.stderr)
            return 1
        version = struct.unpack(">Q", head[4:12])[0]
        manifest_size = struct.unpack(">Q", head[12:20])[0]
        meta_sig_size = struct.unpack(">I", head[20:24])[0]
        manifest = fp.read(manifest_size)
        data_start = 24 + manifest_size + meta_sig_size
    del version

    mf = pp.parse_fields(manifest)
    block_size = pp.get1(mf, 3, 4096)
    wanted = None
    if args.partitions:
        wanted = set(x.strip() for x in args.partitions.split(",") if x.strip())

    os.makedirs(args.outdir, exist_ok=True)
    results = []
    with open(args.payload, "rb") as fp:
        for pb in pp.get(mf, 13):
            f = pp.parse_fields(pb)
            name = pp.get1(f, 1, b"")
            if isinstance(name, bytes):
                name = name.decode("utf-8", "replace")
            if wanted and name not in wanted:
                continue
            new_info = {}
            if pp.get1(f, 7) is not None:
                new_info = pp.parse_partition_info(pp.get1(f, 7))
            size = new_info.get("size", 0)
            path = os.path.join(args.outdir, name + ".img")
            print("[%s] size=%d -> %s" % (name, size, path), flush=True)
            ops = []
            for ob in pp.get(f, 8):
                of = pp.parse_fields(ob)
                dst = []
                for ext in pp.get(of, 6):
                    ef = pp.parse_fields(ext)
                    dst.append((pp.get1(ef, 1, 0), pp.get1(ef, 2, 0)))
                ops.append({
                    "type": pp.get1(of, 1, -1),
                    "data_offset": pp.get1(of, 2, 0),
                    "data_length": pp.get1(of, 3, 0),
                    "sha": pp.get1(of, 8, b"").hex(),
                    "dst": dst,
                })

            h = hashlib.sha256()
            with open(path, "w+b") as out:
                out.truncate(size)
                done = 0
                for idx, op in enumerate(ops):
                    blob = b""
                    if op["data_length"]:
                        fp.seek(data_start + op["data_offset"])
                        blob = fp.read(op["data_length"])
                        if op["sha"] and hashlib.sha256(blob).hexdigest() != op["sha"]:
                            print("    !! 数据块 sha256 不符 op#%d" % idx)
                    data = decompress(op["type"], blob)
                    if op["type"] in (0, 1, 8):
                        need = sum(n for _, n in op["dst"]) * block_size
                        if len(data) != need:
                            print("    !! op#%d 解压长度 %d != 期望 %d"
                                  % (idx, len(data), need))
                        pos = 0
                        for start_block, nblocks in op["dst"]:
                            chunk = data[pos:pos + nblocks * block_size]
                            out.seek(start_block * block_size)
                            out.write(chunk)
                            pos += nblocks * block_size
                    elif op["type"] == 7:  # ZERO
                        for start_block, nblocks in op["dst"]:
                            out.seek(start_block * block_size)
                            out.write(b"\x00" * (nblocks * block_size))
                    # DISCARD / MOVE 等：镜像初始即为零，保持
                    done += len(op["dst"])
                    if (idx + 1) % 500 == 0:
                        print("    进度 %d/%d ops" % (idx + 1, len(ops)), flush=True)
                out.flush()
                out.seek(0)
                while True:
                    buf = out.read(1 << 20)
                    if not buf:
                        break
                    h.update(buf)
            actual = h.hexdigest()
            expect = new_info.get("hash", "")
            print("    sha256=%s\n    期望  =%s\n    一致  =%s"
                  % (actual, expect, actual == expect), flush=True)
            results.append({
                "partition": name, "path": path, "size": size,
                "sha256": actual, "expected": expect, "match": actual == expect,
                "ops": len(ops),
            })

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fp:
            json.dump(results, fp, ensure_ascii=False, indent=2)
        print("JSON 已写: %s" % args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
