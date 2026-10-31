#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
updf_checksum.py —— 计算 / 修正仪表盘升级包 update.bin 的 UPDF 与 ROMA 头校验

算法（T9 实测确认，见 docs/analysis/T9-checksum.md）：
    CRC-32/MPEG-2
      poly   = 0x04C11DB7    （MSB-first / 非反射，表在固件 0x2023D818）
      init   = 0xFFFFFFFF
      xorout = 0x00000000    （不做最终取反）
    校验域（三者同一算法，只是范围不同）：
      UPDF 文件: 整个文件          字段 +0x0C
      BANI 块  : 整个 BANI 块      字段 +0x24
      ROMA 块  : 整个 ROMA 块      字段 +0x0C

用法:
    python3 scripts/updf_checksum.py <update.bin>            # 显示 UPDF 头校验（含比对）
    python3 scripts/updf_checksum.py <update.bin> --bani     # 加算 BANI 校验
    python3 scripts/updf_checksum.py <update.bin> --roma     # 加算 ROMA 头校验
    python3 scripts/updf_checksum.py <update.bin> --all      # 三处全算
    python3 scripts/updf_checksum.py <update.bin> --fix      # 全部重算并写 <update>.fixed.bin
                                                             # 顺序 BANI -> ROMA -> UPDF
"""
import argparse
import os
import struct
import sys
import zlib

UPDF_MAGIC = b'UPDF'
ROMA_MAGIC = b'ROMA'
BANI_MAGIC = b'BANI'
TERMINATOR = 0xFFFFFFFF
ENTRY_SIZE = 12
NAME_LEN = 4

# ---------------------------------------------------------------- CRC

_REV = bytes(int(format(i, '08b')[::-1], 2) for i in range(256))


def _bitrev32(x):
    return int(format(x & 0xFFFFFFFF, '032b')[::-1], 2)


def crc32_mpeg2(data, init=0xFFFFFFFF, xorout=0):
    """CRC-32/MPEG-2。用 zlib 的反射实现 + 整体位反转加速，结果与逐字节 MSB 算法一致。"""
    raw = zlib.crc32(bytes(data).translate(_REV),
                     _bitrev32(init) ^ 0xFFFFFFFF) ^ 0xFFFFFFFF
    return _bitrev32(raw) ^ xorout


def crc32_mpeg2_slow(data, init=0xFFFFFFFF, xorout=0):
    """参考实现（纯 Python MSB-first），用于自检，不用于大文件。"""
    table = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if c & 0x80000000 else (c << 1) & 0xFFFFFFFF
        table.append(c)
    crc = init & 0xFFFFFFFF
    for b in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ table[((crc >> 24) ^ b) & 0xFF]
    return crc ^ xorout


# ---------------------------------------------------------------- 结构解析

def parse_updf_entries(data):
    """从 0x24 起解析 12 字节条目表，直到 0xFFFFFFFF。"""
    out = []
    pos = 0x24
    while pos + ENTRY_SIZE <= len(data):
        raw = data[pos:pos + ENTRY_SIZE]
        name = raw[:NAME_LEN]
        off, size = struct.unpack('<II', raw[NAME_LEN:])
        if off == TERMINATOR:
            break
        out.append({
            'name': name.rstrip(b'\x00').decode('ascii', 'replace'),
            'offset': off,
            'size': size,
            'table_pos': pos,
        })
        pos += ENTRY_SIZE
    return out


def find_entry(entries, name):
    for e in entries:
        if e['name'] == name:
            return e
    return None


# ---------------------------------------------------------------- 计算

def calc_updf(data):
    """返回 (计算值, 存储值, 校验长度)。校验域=整个文件，字段 0x0C..0x0F 置零。"""
    buf = bytearray(data)
    stored = struct.unpack_from('<I', buf, 0x0C)[0]
    buf[0x0C:0x10] = b'\x00' * 4
    return crc32_mpeg2(buf), stored, len(buf)


def calc_roma(data):
    """返回 (计算值, 存储值, 校验长度, roma 偏移)。"""
    roma = find_entry(parse_updf_entries(data), 'ROMA')
    if roma is None:
        raise SystemExit('未找到 ROMA 条目')
    off, size = roma['offset'], roma['size']
    if off + size > len(data):
        raise SystemExit('ROMA 条目越界（声称 %d B，文件仅剩 %d B）'
                         % (size, len(data) - off))
    chunk = bytearray(data[off:off + size])
    if chunk[:4] != ROMA_MAGIC:
        raise SystemExit('ROMA 魔数不符: %r' % bytes(chunk[:4]))
    stored = struct.unpack_from('<I', chunk, 0x0C)[0]
    chunk[0x0C:0x10] = b'\x00' * 4
    return crc32_mpeg2(chunk), stored, size, off


def calc_bani(data):
    """返回 (计算值, 存储值, 校验长度, bani 偏移)。

    BANI 头：+0x20 = 块大小（与 UPDF 条目 size 一致），+0x24 = CRC。
    校验域 = 整块 0x00..size，自身 4 字节置零。
    """
    bani = find_entry(parse_updf_entries(data), 'BANI')
    if bani is None:
        raise SystemExit('未找到 BANI 条目')
    off, size = bani['offset'], bani['size']
    if off + size > len(data):
        raise SystemExit('BANI 条目越界（声称 %d B，文件仅剩 %d B）'
                         % (size, len(data) - off))
    chunk = bytearray(data[off:off + size])
    if chunk[:4] != BANI_MAGIC:
        raise SystemExit('BANI 魔数不符: %r' % bytes(chunk[:4]))
    size_field = struct.unpack_from('<I', chunk, 0x20)[0]
    if size_field != size:
        raise SystemExit('BANI +0x20=0x%X 与条目 size=0x%X 不一致' % (size_field, size))
    stored = struct.unpack_from('<I', chunk, 0x24)[0]
    chunk[0x24:0x28] = b'\x00' * 4
    return crc32_mpeg2(chunk), stored, size, off


def fix_file(path, out_path=None):
    with open(path, 'rb') as f:
        data = bytearray(f.read())
    if data[:4] != UPDF_MAGIC:
        raise SystemExit('不是 UPDF 文件')

    # 修复顺序：由内到外 BANI -> ROMA -> UPDF。
    # 外层校验覆盖内层内容，内层字段一变，外层必须重算。
    bani = find_entry(parse_updf_entries(data), 'BANI')
    if bani:
        off, size = bani['offset'], bani['size']
        chunk = bytearray(data[off:off + size])
        old = struct.unpack_from('<I', chunk, 0x24)[0]
        chunk[0x24:0x28] = b'\x00' * 4
        new = crc32_mpeg2(chunk)
        data[off + 0x24:off + 0x28] = struct.pack('<I', new)
        print('BANI 0x24: 0x%08X -> 0x%08X (offset 0x%X)' % (old, new, off))

    # 顺序很重要：UPDF 头校验覆盖整个文件（含 ROMA 块），
    # 所以必须先修 ROMA 头，再算 UPDF 头，否则 UPDF 会因 ROMA 字段变化而失配。
    roma = find_entry(parse_updf_entries(data), 'ROMA')

    if roma:
        off, size = roma['offset'], roma['size']
        chunk = bytearray(data[off:off + size])
        old = struct.unpack_from('<I', chunk, 0x0C)[0]
        chunk[0x0C:0x10] = b'\x00' * 4
        new = crc32_mpeg2(chunk)
        data[off + 0x0C:off + 0x10] = struct.pack('<I', new)
        print('ROMA 0x0C: 0x%08X -> 0x%08X (offset 0x%X)' % (old, new, off))

    updf_crc, updf_old, _ = calc_updf(data)
    data[0x0C:0x10] = struct.pack('<I', updf_crc)
    print('UPDF 0x0C: 0x%08X -> 0x%08X' % (updf_old, updf_crc))

    if out_path is None:
        root, ext = os.path.splitext(path)
        out_path = root + '.fixed' + (ext or '.bin')
    with open(out_path, 'wb') as f:
        f.write(data)
    print('已写入:', out_path)

    # 复核
    with open(out_path, 'rb') as f:
        chk = f.read()
    u, us, _ = calc_updf(chk)
    print('复核 UPDF: 计算 0x%08X 存储 0x%08X  %s' % (u, us, 'OK' if u == us else 'FAIL'))
    if bani:
        b, bs, _, _ = calc_bani(chk)
        print('复核 BANI: 计算 0x%08X 存储 0x%08X  %s' % (b, bs, 'OK' if b == bs else 'FAIL'))
    if roma:
        r, rs, _, _ = calc_roma(chk)
        print('复核 ROMA: 计算 0x%08X 存储 0x%08X  %s' % (r, rs, 'OK' if r == rs else 'FAIL'))
    return out_path


def report(path, do_roma=False, do_bani=False):
    with open(path, 'rb') as f:
        data = f.read()
    if data[:4] != UPDF_MAGIC:
        raise SystemExit('不是 UPDF 文件（魔数 %r）' % data[:4])
    total = struct.unpack_from('<I', data, 8)[0]
    print('文件     : %s' % path)
    print('大小     : %d (0x%X)，头部声明 0x%X %s'
          % (len(data), len(data), total, '一致' if total == len(data) else '不一致！'))
    print('hw_string: %r' % data[0x10:0x18].rstrip(b'\x00').decode('ascii', 'replace'))

    calc, stored, n = calc_updf(data)
    print('UPDF 头校验 [+0x0C]: 计算 0x%08X  存储 0x%08X  %s（校验域 %d B，字段置零）'
          % (calc, stored, 'OK' if calc == stored else 'MISMATCH', n))

    if do_bani:
        calc, stored, n, off = calc_bani(data)
        print('BANI 校验 [+0x24]: 计算 0x%08X  存储 0x%08X  %s（BANI @0x%X，%d B）'
              % (calc, stored, 'OK' if calc == stored else 'MISMATCH', off, n))

    if do_roma:
        calc, stored, n, off = calc_roma(data)
        print('ROMA 头校验 [+0x0C]: 计算 0x%08X  存储 0x%08X  %s（ROMA @0x%X，%d B）'
              % (calc, stored, 'OK' if calc == stored else 'MISMATCH', off, n))


def main():
    ap = argparse.ArgumentParser(description='UPDF / BANI / ROMA 校验工具')
    ap.add_argument('binfile', nargs='?')
    ap.add_argument('--bani', action='store_true', help='同时计算 BANI 块校验')
    ap.add_argument('--roma', action='store_true', help='同时计算 ROMA 头校验')
    ap.add_argument('--all', action='store_true', help='三处全算')
    ap.add_argument('--fix', action='store_true', help='重算并写新文件（顺序 BANI→ROMA→UPDF）')
    ap.add_argument('-o', '--out', default=None, help='--fix 的输出路径')
    ap.add_argument('--selftest', action='store_true', help='跑 CRC 自检')
    a = ap.parse_args()

    if a.selftest:
        v1 = crc32_mpeg2(b'123456789')
        v2 = crc32_mpeg2_slow(b'123456789')
        print('CRC-32/MPEG-2("123456789") = 0x%08X（期望 0x0376E6E7）' % v1)
        print('快慢实现一致:', v1 == v2 == 0x0376E6E7)
        return

    if a.fix:
        fix_file(a.binfile, a.out)
    else:
        report(a.binfile, do_roma=(a.roma or a.all), do_bani=(a.bani or a.all))


if __name__ == '__main__':
    main()
