#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_instrument.py —— 仪表升级包端到端流水线

把「改资源 → 重打包 ROMA → 重组 update.bin → 修三处 CRC → 重打 instrument.zip → 生成 md5.txt」
串成一条命令。

用法:
  python3 scripts/build_instrument.py \
      --base extracted/instrument/v1_09/update.bin \
      --mcuapp extracted/instrument/v1_09/mcuapp.bin \
      --replace assets/default/raw/images/xx/ADAS_ACCSetB.png=/tmp/new.png \
      --out-dir /tmp/build

  # 也可以直接用已改好的 ROMA 目录
  python3 scripts/build_instrument.py --base <update.bin> --mcuapp <mcuapp.bin> \
      --roma-dir /tmp/roma_edited --out-dir /tmp/build

输出:
  <out-dir>/update.bin        重组后的 UPDF
  <out-dir>/mcuapp.bin        原样复制
  <out-dir>/instrument.zip    含 update.bin + mcuapp.bin
  <out-dir>/md5.txt           32 位大写 MD5，无文件名、无换行（与原包一致）
"""
import argparse
import hashlib
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from updf_checksum import crc32_mpeg2, calc_updf, calc_bani, calc_roma, parse_updf_entries, find_entry
from roma_repack import parse_roma, build_roma, set_crc, rewrap_updf, find_roma


def replace_in_roma(data, repl):
    """repl: dict {roma_path: new_bytes}；返回新的 update.bin 字节。"""
    off, size = find_roma(data)
    blk = data[off:off + size]
    m = parse_roma(blk)
    names = {e['name'] for e in m['entries']}
    missing = [k for k in repl if k not in names]
    if missing:
        raise SystemExit('ROMA 里没有: %s' % missing)
    items = []
    for e in m['entries']:
        blob = repl[e['name']] if e['name'] in repl else blk[e['offset']:e['offset'] + e['size']]
        items.append((e['name'], blob))
    new_roma = set_crc(build_roma(items))
    return rewrap_updf(data, new_roma)


def fix_all_crc(data):
    """BANI -> ROMA -> UPDF，由内到外。返回新字节。"""
    out = bytearray(data)
    b = find_entry(parse_updf_entries(data), 'BANI')
    if b:
        off, size = b['offset'], b['size']
        struct.pack_into('<I', out, off + 0x24, 0)
        struct.pack_into('<I', out, off + 0x24, crc32_mpeg2(bytes(out[off:off + size])))
    r = find_entry(parse_updf_entries(data), 'ROMA')
    if r:
        off, size = r['offset'], r['size']
        struct.pack_into('<I', out, off + 0x0C, 0)
        struct.pack_into('<I', out, off + 0x0C, crc32_mpeg2(bytes(out[off:off + size])))
    struct.pack_into('<I', out, 0x0C, 0)
    struct.pack_into('<I', out, 0x0C, crc32_mpeg2(bytes(out)))
    return bytes(out)


def selfcheck(path):
    d = open(path, 'rb').read()
    ok = True
    u, us, _ = calc_updf(d)
    b, bs, _, _ = calc_bani(d)
    r, rs, _, _ = calc_roma(d)
    for name, calc, stored in (('UPDF', u, us), ('BANI', b, bs), ('ROMA', r, rs)):
        good = calc == stored
        ok = ok and good
        print('  自检 %-4s 计算 0x%08X 存储 0x%08X  %s'
              % (name, calc, stored, 'OK' if good else 'FAIL'))
    total = struct.unpack_from('<I', d, 8)[0]
    print('  自检 total_size: 头=0x%X 实际=0x%X %s'
          % (total, len(d), 'OK' if total == len(d) else 'FAIL'))
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True, help='原始 update.bin')
    ap.add_argument('--mcuapp', required=True)
    ap.add_argument('--replace', action='append', default=[], metavar='ROMA_PATH=FILE')
    ap.add_argument('--roma-dir', help='用该目录的整体内容替换 ROMA（按原顺序）')
    ap.add_argument('--out-dir', required=True)
    a = ap.parse_args()

    os.makedirs(a.out_dir, exist_ok=True)
    data = open(a.base, 'rb').read()
    print('基线: %s (%d 字节)' % (a.base, len(data)))

    repl = {}
    for spec in a.replace:
        path, f = spec.split('=', 1)
        repl[path] = open(f, 'rb').read()
        print('替换 %s <- %s (%d 字节)' % (path, f, len(repl[path])))

    if a.roma_dir:
        off, size = find_roma(data)
        m = parse_roma(data[off:off + size])
        for e in m['entries']:
            p = os.path.join(a.roma_dir, e['name'])
            if os.path.exists(p):
                repl[e['name']] = open(p, 'rb').read()
        print('从目录载入 %d 个文件' % len(repl))

    if repl:
        data = replace_in_roma(data, repl)
        print('ROMA 重组完成: update.bin %d 字节' % len(data))

    data = fix_all_crc(data)
    upd = os.path.join(a.out_dir, 'update.bin')
    open(upd, 'wb').write(data)
    print('写出 %s' % upd)

    mcu_src = a.mcuapp
    mcu_dst = os.path.join(a.out_dir, 'mcuapp.bin')
    open(mcu_dst, 'wb').write(open(mcu_src, 'rb').read())

    zpath = os.path.join(a.out_dir, 'instrument.zip')
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(mcu_dst, 'mcuapp.bin')
        z.write(upd, 'update.bin')
    print('写出 %s (%d 字节)' % (zpath, os.path.getsize(zpath)))

    md5 = hashlib.md5(open(zpath, 'rb').read()).hexdigest().upper()
    mpath = os.path.join(a.out_dir, 'md5.txt')
    open(mpath, 'w').write(md5)          # 无文件名、无换行，与原包一致
    print('写出 %s: %s' % (mpath, md5))

    print('自检:')
    ok = selfcheck(upd)
    # zip 自检：解回来必须等于写进去的
    with zipfile.ZipFile(zpath) as z:
        same = z.read('update.bin') == data
    print('  自检 zip 内 update.bin 与磁盘一致: %s' % ('OK' if same else 'FAIL'))
    return 0 if (ok and same) else 1


if __name__ == '__main__':
    sys.exit(main())
