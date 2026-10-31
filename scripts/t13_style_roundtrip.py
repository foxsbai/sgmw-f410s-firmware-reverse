#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t13_style_roundtrip.py —— AWTK 样式表(default.bin) 的解析 + 重建往返验证（加分项）

格式（见 scripts/awtk_style2tree.py 头注释，T1 逆向 + T11 复核）：
  0x00  u32 magic 0xFAFBFCFD
  0x04  u32 0
  0x08  u32 record_count
  0x0C  u32 data_offset
  0x10  32B 默认 state 槽
  0x30  32B 默认 style 槽
  0x50  条目区, 每条 100B: type[32] + u32 off + state[32] + style[32]
  ...   32B 尾部槽（"window"），正好填到 data_offset
  data_offset 起: record*, 每条 u32 prop_count + props{type u8, klen u8, vlen u16, key, value}
"""
import struct
import sys

MAGIC = 0xFAFBFCFD
SLOT = 32
ENTRY = 100


def parse(d):
    magic, zero, count, data_off = struct.unpack_from('<IIII', d, 0)
    if magic != MAGIC:
        raise SystemExit('magic 不符')
    state = d[0x10:0x30]
    style = d[0x30:0x50]
    entries = []
    pos = 0x50
    while pos + ENTRY <= data_off:
        t = d[pos:pos + SLOT]
        off = struct.unpack_from('<I', d, pos + SLOT)[0]
        st = d[pos + 0x24:pos + 0x24 + SLOT]
        sn = d[pos + 0x44:pos + 0x44 + SLOT]
        entries.append({'type': t, 'off': off, 'state': st, 'style': sn})
        pos += ENTRY
    trail = d[pos:data_off]
    recs = []
    p = data_off
    while p < len(d):
        base = p
        cnt = struct.unpack_from('<I', d, p)[0]
        p += 4
        props = []
        for _ in range(cnt):
            typ = d[p]
            klen = d[p + 1]
            vlen = struct.unpack_from('<H', d, p + 2)[0]
            p += 4
            key = d[p:p + klen]
            p += klen
            val = d[p:p + vlen]
            p += vlen
            props.append((typ, key, val))
        recs.append({'base': base, 'props': props})
    return {'count': count, 'data_off': data_off, 'state': state, 'style': style,
            'entries': entries, 'trail': trail, 'recs': recs}


def build(m, recompute_offsets=True):
    out = bytearray(struct.pack('<IIII', MAGIC, 0, m['count'], m['data_off']))
    out += m['state'] + m['style']
    assert len(out) == 0x50
    data = bytearray()
    offs = []
    for r in m['recs']:
        offs.append(m['data_off'] + len(data))
        data += struct.pack('<I', len(r['props']))
        for typ, key, val in r['props']:
            data += struct.pack('<BBH', typ, len(key), len(val)) + key + val
    # 实测：条目区 187 条，指向记录区 records[1..187]；
    # records[0] 是无条目引用的"默认记录"（bg_color/border_color/...）。
    shift = 1 if len(offs) == len(m['entries']) + 1 else 0
    for i, e in enumerate(m['entries']):
        out += e['type']
        idx = i + shift
        out += struct.pack('<I', offs[idx] if recompute_offsets and idx < len(offs) else e['off'])
        out += e['state'] + e['style']
    out += m['trail']
    assert len(out) == m['data_off'], (len(out), m['data_off'])
    out += data
    return bytes(out)


def main():
    paths = sys.argv[1:] or [
        'extracted/instrument/v1_09/roma/assets/default/raw/styles/default.bin']
    for p in paths:
        d = open(p, 'rb').read()
        m = parse(d)
        b = build(m)
        same = b == d
        print('%-70s %7d B  records=%d entries=%d  %s'
              % (p.split('instrument/')[-1], len(d), m['count'], len(m['entries']),
                 'byte-identical ✅' if same else 'MISMATCH ❌'))
        if not same:
            n = min(len(b), len(d))
            i = next((k for k in range(n) if b[k] != d[k]), n)
            print('  首个差异 0x%X' % i)
            print('  原 %s' % d[max(0, i - 8):i + 16].hex(' '))
            print('  新 %s' % b[max(0, i - 8):i + 16].hex(' '))
        # 偏移是否自洽
        stored = [e['off'] for e in m['entries']]
        calc = [r['base'] for r in m['recs']]
        # 实测条目指向 records[1..]，records[0] 是无引用的默认记录
        calc = calc[1:] if len(calc) == len(stored) + 1 else calc
        print('   条目偏移与记录起点一致: %s (%d/%d)'
              % ('是' if stored == calc else '否',
                 sum(1 for a, c in zip(stored, calc) if a == c), len(stored)))


if __name__ == '__main__':
    main()
