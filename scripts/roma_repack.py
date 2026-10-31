#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
roma_repack.py —— ROMA 资源包重打包 / 单文件替换 / 校验修复

实测布局（T14，三版本 845+557+557 条全部吻合）：
  0x00  u32 magic "ROMA"
  0x04  u32 文件数 n
  0x08  u32 块大小 size
  0x0C  u32 CRC（CRC-32/MPEG-2，见 updf_checksum.py）
  0x10  条目表 n × 72B: 路径[64] + u32 offset + u32 size
  数据区起点 = align64(0x10 + 72n)     （表中无空隙时正好 64 对齐）
  每个文件起点 = 前一个起点 + align64(size)；条目间用 0xFF 填充
  块尾 = 最后一个文件起点 + align64(size)（即整块 64 对齐）

**注意：对齐是 64 字节，不是 32 字节。** 32 是 64 的弱化版，用 32 会在
约一半的条目上算错偏移（实测 v1_09 只有 416/845 命中）。

用法:
  python3 scripts/roma_repack.py --list update.bin
  python3 scripts/roma_repack.py --check update.bin                 # 原样重建并比对
  python3 scripts/roma_repack.py --from-dir roma/ --order update.bin --out roma.bin
  python3 scripts/roma_repack.py --replace <ROMA内路径> --with new.png --in update.bin --out new.bin
  python3 scripts/roma_repack.py --fix-crc update.bin [--out new.bin]
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from updf_checksum import (crc32_mpeg2, parse_updf_entries, find_entry,
                           calc_bani)

ROMA_MAGIC = b'ROMA'
HDR = 16
ENTRY = 72
NAME_LEN = 64


def a64(x):
    return (x + 63) // 64 * 64


# ---------------------------------------------------------------- 解析

def find_roma(data):
    e = find_entry(parse_updf_entries(data), 'ROMA')
    if e is None:
        raise SystemExit('UPDF 条目表里没有 ROMA')
    return e['offset'], e['size']


def parse_roma(blk):
    magic, count, size, crc = struct.unpack_from('<4sIII', blk, 0)
    if magic != ROMA_MAGIC:
        raise SystemExit('ROMA magic 不符: %r' % magic)
    if len(blk) < size:
        raise SystemExit('ROMA 块被截断: 有 %d，声明 %d' % (len(blk), size))
    entries = []
    for i in range(count):
        b = HDR + i * ENTRY
        name = blk[b:b + NAME_LEN].split(b'\x00')[0].decode('utf-8', 'replace')
        off, sz = struct.unpack_from('<II', blk, b + NAME_LEN)
        entries.append({'name': name, 'offset': off, 'size': sz,
                        'table_pos': b})
    return {'magic': magic, 'count': count, 'size': size, 'crc': crc,
            'entries': entries}


# ---------------------------------------------------------------- 重建

def build_roma(items, count=None):
    """items = [(name, bytes)]，按给定顺序排布。返回 ROMA 块字节（CRC 字段留 0）。"""
    n = len(items)
    table_end = HDR + n * ENTRY
    data_start = a64(table_end)
    out = bytearray(struct.pack('<4sIII', ROMA_MAGIC, n, 0, 0))
    out += b'\x00' * (n * ENTRY)                 # 条目表占位
    out += b'\xff' * (data_start - table_end)    # 表与数据区之间的填充
    positions = []
    for name, blob in items:
        nb = name.encode('utf-8')
        if len(nb) >= NAME_LEN:
            raise SystemExit('路径过长(%d): %s' % (len(nb), name))
        pos = len(out)
        assert pos % 64 == 0, '偏移未对齐: 0x%X' % pos
        positions.append((nb, pos, len(blob)))
        out += blob
        out += b'\xff' * (a64(len(blob)) - len(blob))
    # 回填条目表
    for i, (nb, pos, sz) in enumerate(positions):
        b = HDR + i * ENTRY
        out[b:b + len(nb)] = nb
        struct.pack_into('<II', out, b + NAME_LEN, pos, sz)
    struct.pack_into('<I', out, 8, len(out))     # size
    return bytes(out)


def rebuild_from_block(blk):
    """按原条目顺序、原内容重建 ROMA（用于 M1 验证）。"""
    m = parse_roma(blk)
    items = []
    for e in m['entries']:
        items.append((e['name'], blk[e['offset']:e['offset'] + e['size']]))
    return build_roma(items), m


def set_crc(blk):
    b = bytearray(blk)
    struct.pack_into('<I', b, 0x0C, 0)
    struct.pack_into('<I', b, 0x0C, crc32_mpeg2(b))
    return bytes(b)


# ---------------------------------------------------------------- UPDF 重组

def rewrap_updf(data, new_roma):
    """把新 ROMA 块装回 update.bin，更新 UPDF 条目表与总长度，并修 CRC。

    布局假设（实测）：ROMA 是最后一个条目，其后到 EOF 没有别的内容。
    """
    off, old_size = find_roma(data)
    if off + old_size != len(data):
        raise SystemExit('ROMA 之后还有 %d 字节内容，本工具不支持'
                         % (len(data) - off - old_size))
    out = bytearray(data[:off]) + new_roma
    # 更新 UPDF 条目表里的 ROMA size
    entries = parse_updf_entries(data)
    roma = find_entry(entries, 'ROMA')
    struct.pack_into('<I', out, roma['table_pos'] + 8, len(new_roma))
    # 更新 UPDF 头总长度
    struct.pack_into('<I', out, 0x08, len(out))
    # 修 ROMA 自身 CRC，再修 UPDF CRC（顺序不能反）
    roma_off = off
    struct.pack_into('<I', out, roma_off + 0x0C, 0)
    struct.pack_into('<I', out, roma_off + 0x0C,
                     crc32_mpeg2(bytes(out[roma_off:roma_off + len(new_roma)])))
    struct.pack_into('<I', out, 0x0C, 0)
    struct.pack_into('<I', out, 0x0C, crc32_mpeg2(bytes(out)))
    return bytes(out)


# ---------------------------------------------------------------- 命令

def cmd_list(path):
    data = open(path, 'rb').read()
    off, size = find_roma(data)
    blk = data[off:off + size]
    m = parse_roma(blk)
    print('ROMA @0x%X  size=0x%X  count=%d  crc=0x%08X' % (off, size, m['count'], m['crc']))
    for i, e in enumerate(m['entries'][:20]):
        print('  [%3d] %-60s off=0x%08X size=%d' % (i, e['name'], e['offset'], e['size']))
    if m['count'] > 20:
        print('  ... 共 %d 条' % m['count'])


def cmd_check(path):
    data = open(path, 'rb').read()
    off, size = find_roma(data)
    blk = data[off:off + size]
    new, m = rebuild_from_block(blk)
    new = set_crc(new)          # 重建时 CRC 字段留 0，比较前按同规则补上
    if new == blk:
        print('M1 ROMA 原样重建: byte-identical ✅  (%d 条, %d 字节)' % (m['count'], size))
        return 0
    n = min(len(new), len(blk))
    i = next((k for k in range(n) if new[k] != blk[k]), n)
    print('M1 ROMA 原样重建: 不一致 ❌  首个差异 0x%X  长度 %d vs %d'
          % (i, len(blk), len(new)))
    print('  原始 %s' % blk[max(0, i - 16):i + 16].hex(' '))
    print('  重建 %s' % new[max(0, i - 16):i + 16].hex(' '))
    return 1


def cmd_from_dir(dirpath, order_from, out):
    data = open(order_from, 'rb').read()
    off, size = find_roma(data)
    m = parse_roma(data[off:off + size])
    items = []
    missing = []
    for e in m['entries']:
        p = os.path.join(dirpath, e['name'])
        if not os.path.exists(p):
            missing.append(e['name'])
            continue
        items.append((e['name'], open(p, 'rb').read()))
    if missing:
        print('警告: %d 个文件缺失（跳过）: %s ...' % (len(missing), missing[:3]))
    blk = set_crc(build_roma(items))
    open(out, 'wb').write(blk)
    print('已写出 %s: %d 条, %d 字节' % (out, len(items), len(blk)))
    return 0


def cmd_replace(target, with_path, updf_in, out):
    data = open(updf_in, 'rb').read()
    off, size = find_roma(data)
    blk = data[off:off + size]
    m = parse_roma(blk)
    newblob = open(with_path, 'rb').read()
    items, found, old_len = [], False, 0
    for e in m['entries']:
        if e['name'] == target:
            items.append((e['name'], newblob))
            found = True
            old_len = e['size']
        else:
            items.append((e['name'], blk[e['offset']:e['offset'] + e['size']]))
    if not found:
        raise SystemExit('ROMA 里没有这个路径: %s' % target)
    new_roma = set_crc(build_roma(items))
    newdata = rewrap_updf(data, new_roma)
    open(out, 'wb').write(newdata)
    print('替换 %s: %d -> %d 字节' % (target, old_len, len(newblob)))
    print('ROMA: 0x%X -> 0x%X  文件: %d -> %d'
          % (size, len(new_roma), len(data), len(newdata)))
    return 0


def cmd_fix_crc(path, out):
    data = open(path, 'rb').read()
    off, size = find_roma(data)
    blk = data[off:off + size]
    fixed = set_crc(blk)
    if fixed == blk:
        # ROMA 未变，只需重算 UPDF
        new = bytearray(data)
        crc = crc32_mpeg2(bytes(new[:0x0C]) + b'\x00' * 4 + bytes(new[0x10:]))
        struct.pack_into('<I', new, 0x0C, crc)
        changed = '仅 UPDF CRC'
    else:
        new = rewrap_updf(data, fixed)
        changed = 'ROMA + UPDF CRC'
    open(out, 'wb').write(new)
    print('已修 %s -> %s (%s)' % (changed, out, path))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--list', metavar='UPDATE')
    ap.add_argument('--check', metavar='UPDATE')
    ap.add_argument('--from-dir', metavar='DIR')
    ap.add_argument('--order', metavar='UPDATE', help='--from-dir 时按该包的条目顺序')
    ap.add_argument('--replace', metavar='PATH')
    ap.add_argument('--with', dest='with_file', metavar='FILE')
    ap.add_argument('--in', dest='in_file', metavar='UPDATE')
    ap.add_argument('--fix-crc', metavar='UPDATE')
    ap.add_argument('--out')
    a = ap.parse_args()

    if a.list:
        cmd_list(a.list); return 0
    if a.check:
        return cmd_check(a.check)
    if a.from_dir:
        if not (a.order and a.out):
            sys.exit('--from-dir 需要 --order 与 --out')
        return cmd_from_dir(a.from_dir, a.order, a.out)
    if a.replace:
        if not (a.with_file and a.in_file and a.out):
            sys.exit('--replace 需要 --with / --in / --out')
        return cmd_replace(a.replace, a.with_file, a.in_file, a.out)
    if a.fix_crc:
        return cmd_fix_crc(a.fix_crc, a.out or (a.fix_crc + '.fixed'))
    ap.print_help()
    return 1


if __name__ == '__main__':
    sys.exit(main())
