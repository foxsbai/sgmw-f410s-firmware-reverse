#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
diff_roma.py —— 对比两个已解出的 ROMA 资源目录

用法:
    python3 scripts/diff_roma.py <dirA> <dirB> [--md]

输出: 文件数、路径增删、同名文件尺寸/哈希变化、按目录统计。
"""

import argparse
import hashlib
import os
from collections import defaultdict


def scan(root):
    result = {}
    for dirpath, _, filenames in os.walk(root):
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            st = os.stat(full)
            h = hashlib.md5(open(full, "rb").read()).hexdigest()
            result[rel] = {"size": st.st_size, "md5": h}
    return result


def group_of(path):
    parts = path.split(os.sep)
    if path.startswith("audio"):
        return "audio/"
    if "/raw/images" in path:
        return "assets/.../images"
    if "/raw/fonts" in path:
        return "assets/.../fonts"
    if "/raw/ui" in path:
        return "assets/.../ui"
    if "/raw/styles" in path:
        return "assets/.../styles"
    if path.endswith(".inc"):
        return "assets/__assets_default.inc"
    if path.endswith(".bin"):
        return "bin"
    return "/".join(parts[:3])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--md", action="store_true")
    args = ap.parse_args()

    A = scan(args.a)
    B = scan(args.b)
    only_a = sorted(set(A) - set(B))
    only_b = sorted(set(B) - set(A))
    common = sorted(set(A) & set(B))
    changed = [p for p in common if A[p]["md5"] != B[p]["md5"]]
    added_bytes = sum(B[p]["size"] for p in only_b) + sum(B[p]["size"] - A[p]["size"] for p in changed)
    removed_bytes = sum(A[p]["size"] for p in only_a) + sum(A[p]["size"] - B[p]["size"] for p in changed)

    print(f"A = {args.a}")
    print(f"B = {args.b}")
    print(f"A 文件数 {len(A)}  B 文件数 {len(B)}")
    print(f"仅 A 有 (删除): {len(only_a)}")
    print(f"仅 B 有 (新增): {len(only_b)}")
    print(f"共有: {len(common)}  其中内容变化: {len(changed)}  未变: {len(common)-len(changed)}")
    print(f"净字节变化: +{added_bytes} / -{removed_bytes}  => {added_bytes-removed_bytes:+d}")
    print()

    def group_stats(paths, label):
        g = defaultdict(list)
        for p in paths:
            g[group_of(p)].append(p)
        print(f"[{label}] 按目录:")
        for k in sorted(g):
            print(f"  {k:28} {len(g[k]):5}  例: {g[k][0]}")
        print()
        return g

    if only_a:
        ga = group_stats(only_a, "仅 A")
        print("仅 A 有明细 (前 80):")
        for p in only_a[:80]:
            print(f"  - {p}  ({A[p]['size']})")
        print()
    if only_b:
        gb = group_stats(only_b, "仅 B")
        print("仅 B 有明细 (前 120):")
        for p in only_b[:120]:
            print(f"  + {p}  ({B[p]['size']})")
        print()
    if changed:
        gc = group_stats(changed, "变化")
        print("内容变化明细 (前 120, 按尺寸差排序):")
        for p in sorted(changed, key=lambda x: -abs(B[x]["size"] - A[x]["size"]))[:120]:
            print(f"  ~ {p}  {A[p]['size']} -> {B[p]['size']}  ({B[p]['size']-A[p]['size']:+d})")


if __name__ == "__main__":
    main()
