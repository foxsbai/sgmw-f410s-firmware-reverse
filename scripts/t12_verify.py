#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t12_verify.py —— 独立复核 BANI 块 +0x24 校验（不引用 updf_checksum.py）

实现：自建 256 项 MSB-first 表（poly 0x04C11DB7），逐字节：
    crc = ((crc << 8) & 0xFFFFFFFF) ^ table[((crc >> 24) ^ byte) & 0xFF]
init = 0xFFFFFFFF，无最终取反。
"""
import struct
import sys
import zlib  # 只用于自检对拍

# 手写表
TABLE = []
for i in range(256):
    c = i << 24
    for _ in range(8):
        c = ((c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if (c & 0x80000000) else (c << 1) & 0xFFFFFFFF
    TABLE.append(c)


def crc_msb(data, crc=0xFFFFFFFF):
    for b in data:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ TABLE[((crc >> 24) ^ b) & 0xFF]
    return crc


def ref_crc(data):
    """用 zlib + 位反转做交叉对拍（第二实现）"""
    rev = bytes(int(format(i, '08b')[::-1], 2) for i in range(256))
    br = lambda x: int(format(x & 0xFFFFFFFF, '032b')[::-1], 2)
    return br(zlib.crc32(bytes(data).translate(rev), 0) ^ 0xFFFFFFFF)


def updf_entries(d):
    out = {}
    pos = 0x24
    while pos + 12 <= len(d):
        name = d[pos:pos + 4]
        off, size = struct.unpack_from('<II', d, pos + 4)
        if off == 0xFFFFFFFF:
            break
        out[name.rstrip(b'\x00').decode('ascii', 'replace')] = (off, size)
        pos += 12
    return out


def bani_info(d, off):
    head = d[off:off + 0x40]
    magic = head[:4]
    frames, w, h, fps, _, size, stored = struct.unpack_from('<7I', head, 0x0C)
    return {
        'magic': magic, 'frames': frames, 'w': w, 'h': h, 'fps': fps,
        'size_field': size, 'stored_crc': stored,
        'b32': struct.unpack_from('<I', head, 0x30)[0],
        'b34': struct.unpack_from('<I', head, 0x34)[0],
    }


def main():
    files = sys.argv[1:] or [
        'extracted/instrument/v1_06/update.bin',
        'extracted/instrument/v1_09/update.bin',
        'extracted/instrument/v3_0_14/update.bin',
    ]
    print(f"{'文件':10}{'BANI@':>10}{'size':>10}{'stored':>12}{'calc':>12} 结果  frames  w x h  fps  +0x30")
    for p in files:
        d = open(p, 'rb').read()
        e = updf_entries(d)
        off, sz = e['BANI']
        bi = bani_info(d, off)
        blk = bytearray(d[off:off + sz])
        blk[0x24:0x28] = b'\0\0\0\0'
        calc = crc_msb(blk)
        alt = ref_crc(blk)
        ok = calc == bi['stored_crc'] and alt == calc
        name = p.split('/')[-2]
        print(f"{name:10}{off:>10x}{sz:>10x}{bi['stored_crc']:>12x}{calc:>12x} "
              f"{'PASS' if ok else 'FAIL'}  {bi['frames']:>4}  {bi['w']}x{bi['h']}  {bi['fps']:>3}  0x{bi['b32']:x}")
        # 独立性检查：两种实现必须一致
        assert calc == alt, '两种实现不一致!'
        # 块大小字段与 UPDF 条目是否一致
        assert bi['size_field'] == sz, f"BANI +0x20={bi['size_field']:x} != 条目 size={sz:x}"


if __name__ == '__main__':
    main()
