#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析 Android repo manifest（V4.03.05.xml）→ CSV + 统计。

用法:
  python3 scripts/parse_manifest.py <manifest.xml> --csv <out.csv> [--json <out.json>]
"""
import argparse
import collections
import csv
import json
import sys
import xml.etree.ElementTree as ET


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xml")
    ap.add_argument("--csv", required=True)
    ap.add_argument("--json")
    args = ap.parse_args()

    tree = ET.parse(args.xml)
    root = tree.getroot()

    remotes = []
    for r in root.findall("remote"):
        remotes.append({"name": r.get("name"), "fetch": r.get("fetch"),
                        "review": r.get("review")})
    default = root.find("default")
    default_info = {
        "remote": default.get("remote") if default is not None else None,
        "revision": default.get("revision") if default is not None else None,
        "sync-j": default.get("sync-j") if default is not None else None,
    }

    projects = []
    for p in root.iter("project"):
        projects.append({
            "path": p.get("path") or "",
            "name": p.get("name") or "",
            "revision": p.get("revision") or "",
            "upstream": p.get("upstream") or "",
            "groups": p.get("groups") or "",
            "remote": p.get("remote") or "",
            "clone_depth": p.get("clone-depth") or "",
        })

    copyfiles = []
    for c in root.iter("copyfile"):
        copyfiles.append({"dest": c.get("dest") or "", "src": c.get("src") or ""})
    removes = []
    for r in root.iter("remove-project"):
        removes.append({"name": r.get("name") or ""})

    by_first = collections.Counter()
    by_second = collections.Counter()
    by_remote = collections.Counter()
    for p in projects:
        seg = p["path"].split("/")
        by_first[seg[0] if seg and seg[0] else "(空路径)"] += 1
        if len(seg) >= 2:
            by_second[seg[0] + "/" + seg[1]] += 1
        by_remote[p["remote"] or "(默认)"] += 1

    with open(args.csv, "w", newline="", encoding="utf-8") as fp:
        w = csv.DictWriter(fp, fieldnames=["path", "name", "revision", "upstream",
                                           "groups", "remote", "clone_depth"])
        w.writeheader()
        for p in projects:
            w.writerow(p)

    print("文件: %s" % args.xml)
    print("remote 数: %d" % len(remotes))
    for r in remotes:
        print("  %-24s fetch=%s" % (r["name"], r["fetch"]))
    print("default: %s" % default_info)
    print("project 总数: %d" % len(projects))
    print("copyfile: %d 条" % len(copyfiles))
    for c in copyfiles:
        print("  %s -> %s" % (c["src"], c["dest"]))
    print("remove-project: %d 条" % len(removes))
    for r in removes:
        print("  %s" % r["name"])
    print()
    print("按 path 首段:")
    for k, v in by_first.most_common():
        print("  %-12s %4d" % (k, v))
    print()
    print("按 path 前两段 (top 20):")
    for k, v in by_second.most_common(20):
        print("  %-32s %4d" % (k, v))
    print()
    print("按 remote:")
    for k, v in by_remote.most_common():
        print("  %-24s %4d" % (k, v))
    print()
    print("定制相关（vendor/sgmw*、vendor/pateo、vendor/xauto、device/*car）：")
    for p in projects:
        path = p["path"]
        if path.startswith(("vendor/sgmw", "vendor/pateo", "vendor/xauto")) or "car" in path.split("/")[-1]:
            print("  %-60s rev=%s" % (path or p["name"], p["revision"][:12]))

    if args.json:
        obj = {
            "xml": args.xml,
            "remotes": remotes,
            "default": default_info,
            "project_count": len(projects),
            "by_first_segment": dict(by_first),
            "by_second_segment": dict(by_second),
            "by_remote": dict(by_remote),
            "copyfile": copyfiles,
            "remove_project": removes,
        }
        with open(args.json, "w", encoding="utf-8") as fp:
            json.dump(obj, fp, ensure_ascii=False, indent=2)
        print("JSON 已写: %s" % args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
