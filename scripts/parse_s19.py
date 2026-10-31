#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析 Motorola S-record（S19）文件：校验和、地址分布、间隙，可选导出 bin。

用法:
  python3 scripts/parse_s19.py <file.s19> [--bin out.bin] [--base 0x...]
"""
import argparse
import sys


def parse_line(line):
    line = line.strip()
    if len(line) < 4 or line[0] != "S":
        return None
    typ = line[1]
    try:
        count = int(line[2:4], 16)
    except ValueError:
        return None
    body = bytes.fromhex(line[2:])
    # body = count + addr + data + checksum
    data_and_csum = body[1:]
    data = data_and_csum[:-1]
    csum = data_and_csum[-1]
    ok = ((sum(body) & 0xFF) == 0xFF)
    addr_len = {"0": 2, "1": 2, "2": 3, "3": 4, "5": 2, "6": 3,
                "7": 4, "8": 3, "9": 2}.get(typ, 2)
    if len(data) < addr_len:
        return None
    addr = int.from_bytes(data[:addr_len], "big")
    payload = data[addr_len:]
    return {"type": typ, "addr": addr, "data": payload, "ok": ok,
            "count": count, "len": len(line)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("s19")
    ap.add_argument("--bin")
    ap.add_argument("--base")
    args = ap.parse_args()

    recs = []
    bad = 0
    total_lines = 0
    with open(args.s19, "r", encoding="ascii", errors="replace") as fp:
        for line in fp:
            total_lines += 1
            r = parse_line(line)
            if r is None:
                continue
            if not r["ok"]:
                bad += 1
            recs.append(r)

    by_type = {}
    for r in recs:
        t = r["type"]
        d = by_type.setdefault(t, {"count": 0, "bytes": 0,
                                   "min": 1 << 64, "max": 0})
        d["count"] += 1
        if r["data"]:
            d["bytes"] += len(r["data"])
            d["min"] = min(d["min"], r["addr"])
            d["max"] = max(d["max"], r["addr"] + len(r["data"]) - 1)

    print("文件: %s" % args.s19)
    print("行数: %d，有效记录: %d，校验失败: %d" % (total_lines, len(recs), bad))
    for t in sorted(by_type):
        d = by_type[t]
        print("  S%s: %5d 条, %7d 字节, 地址 0x%X–0x%X"
              % (t, d["count"], d["bytes"], d["min"], d["max"]))

    # 只统计数据记录（S1/S2/S3）的地址覆盖与间隙
    data_recs = [r for r in recs if r["type"] in ("1", "2", "3") and r["data"]]
    data_recs.sort(key=lambda r: r["addr"])
    gaps = []
    cur = None
    runs = []
    for r in data_recs:
        if cur is None:
            cur = [r["addr"], r["addr"] + len(r["data"])]
            continue
        if r["addr"] <= cur[1]:
            cur[1] = max(cur[1], r["addr"] + len(r["data"]))
        else:
            runs.append(tuple(cur))
            gaps.append((cur[1], r["addr"]))
            cur = [r["addr"], r["addr"] + len(r["data"])]
    if cur:
        runs.append(tuple(cur))
    print("连续区段: %d 段" % len(runs))
    for a, b in runs:
        print("  0x%08X – 0x%08X  (%d 字节)" % (a, b - 1, b - a))
    print("间隙: %d 处" % len(gaps))
    for a, b in gaps[:20]:
        print("  0x%08X – 0x%08X  (%d 字节)" % (a, b - 1, b - a))

    # 起始地址记录
    for r in recs:
        if r["type"] in ("7", "8", "9"):
            print("起始地址记录 S%s: 0x%X" % (r["type"], r["addr"]))

    if args.bin:
        base = int(args.base, 0) if args.base else runs[0][0]
        end = runs[-1][1]
        buf = bytearray(end - base)
        for r in data_recs:
            off = r["addr"] - base
            buf[off:off + len(r["data"])] = r["data"]
        with open(args.bin, "wb") as fp:
            fp.write(buf)
        print("已导出 %s：base=0x%X size=%d" % (args.bin, base, len(buf)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
