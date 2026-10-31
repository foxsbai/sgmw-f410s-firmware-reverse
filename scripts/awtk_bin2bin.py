#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
awtk_bin2bin.py —— AWTK 二进制 UI 描述(.bin) 的解析 / 原样回写 / 编辑 / XML 互转

格式（与上游 ui_loader_default 一致，T1+T11 双重验证）:
    u32  magic = 0x11221212
    widget_list := widget* 0x00
    widget :=
        char type[32]           NUL 补齐的控件类型槽
        int32 x, y, w, h        布局
        (key\\0 value\\0)*       属性对
        0x00                    属性表结束
        widget_list             子控件表（空表就是单个 0x00）
文件 = magic + widget_list

用法:
  # M1 原样往返校验（不写文件）
  python3 scripts/awtk_bin2bin.py <a.bin> --check

  # M2 编辑：改布局 / 改属性，输出到新文件
  python3 scripts/awtk_bin2bin.py <a.bin> --set-layout "0/2" 10,20,300,80 --out /tmp/x.bin
  python3 scripts/awtk_bin2bin.py <a.bin> --set "0/2.image=DrivingBg3" --out /tmp/x.bin

  # M3 XML
  python3 scripts/awtk_bin2bin.py <a.bin> --to-xml /tmp/a.xml
  python3 scripts/awtk_bin2bin.py <a.xml> --from-xml /tmp/b.bin --check-only
"""
import argparse
import json
import struct
import sys

MAGIC = 0x11221212
TYPE_SLOT = 32
DESC_SIZE = TYPE_SLOT + 16


# ---------------------------------------------------------------- 解析

def parse(data):
    if len(data) < 4:
        raise ValueError('文件过短')
    magic = struct.unpack_from('<I', data, 0)[0]
    if magic != MAGIC:
        raise ValueError('magic 不符: 0x%08X' % magic)
    pos, nodes = _parse_list(data, 4, 0)
    return nodes, pos


def _parse_list(data, pos, depth):
    nodes = []
    while True:
        if pos >= len(data):
            return pos, nodes
        if data[pos] == 0:
            return pos + 1, nodes
        if pos + DESC_SIZE > len(data):
            raise ValueError('截断: 控件描述 @0x%X' % pos)
        t = data[pos:pos + TYPE_SLOT].split(b'\x00')[0].decode('utf-8', 'replace')
        x, y, w, h = struct.unpack_from('<iiii', data, pos + TYPE_SLOT)
        pos += DESC_SIZE
        props = []
        while True:
            j = data.find(b'\x00', pos)
            if j < 0:
                raise ValueError('属性键未终止 @0x%X' % pos)
            k = data[pos:j].decode('utf-8', 'replace')
            pos = j + 1
            if k == '':
                break
            j = data.find(b'\x00', pos)
            if j < 0:
                raise ValueError('属性值未终止 @0x%X' % pos)
            v = data[pos:j].decode('utf-8', 'replace')
            pos = j + 1
            props.append([k, v])
        pos, children = _parse_list(data, pos, depth + 1)
        nodes.append({'type': t, 'x': x, 'y': y, 'w': w, 'h': h,
                      'props': props, 'children': children})


# ---------------------------------------------------------------- 序列化

def serialize(nodes):
    out = bytearray(struct.pack('<I', MAGIC))
    _ser_list(out, nodes, top=True)
    return bytes(out)


def _ser_list(out, nodes, top=False):
    for n in nodes:
        t = n['type'].encode('utf-8')
        if len(t) > TYPE_SLOT:
            raise ValueError('控件类型过长(%d): %r' % (len(t), n['type']))
        out += t + b'\x00' * (TYPE_SLOT - len(t))
        out += struct.pack('<iiii', n['x'], n['y'], n['w'], n['h'])
        for k, v in n['props']:
            kb, vb = k.encode('utf-8'), v.encode('utf-8')
            if b'\x00' in kb or b'\x00' in vb:
                raise ValueError('属性含 NUL')
            out += kb + b'\x00' + vb + b'\x00'
        out += b'\x00'                      # 属性表结束
        _ser_list(out, n['children'])       # 子控件表（含结束符）
    if not top:
        out += b'\x00'                      # 子控件列表结束符（顶层列表无结束符，到 EOF 为止）


# ---------------------------------------------------------------- 工具

def first_diff(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    return None if len(a) == len(b) else n


def describe_diff(a, b, pos):
    lo = max(0, pos - 16)
    print('首个差异: 0x%X' % pos)
    print('  原始 %s' % a[lo:pos + 24].hex(' '))
    print('  重写 %s' % b[lo:pos + 24].hex(' '))
    print('  长度: 原始 %d  重写 %d' % (len(a), len(b)))


def find_path(nodes, path):
    """path 形如 '0/2/1'，返回 (节点, 父列表, 下标)。"""
    idx = [int(x) for x in path.split('/')]
    lst = nodes
    parent = None
    for i, k in enumerate(idx):
        if k >= len(lst):
            raise SystemExit('路径越界: %s' % path)
        node = lst[k]
        parent = lst
        if i == len(idx) - 1:
            return node, parent, k
        lst = node['children']


def count(nodes):
    return sum(1 + count(n['children']) for n in nodes)


def to_xml(nodes, indent=0):
    pad = '  ' * indent
    out = []
    for n in nodes:
        attrs = 'x="%d" y="%d" w="%d" h="%d"' % (n['x'], n['y'], n['w'], n['h'])
        out.append('%s<%s %s>' % (pad, n['type'], attrs))
        for k, v in n['props']:
            out.append('%s  <property name="%s" value="%s"/>' % (pad, esc(k), esc(v)))
        out.extend(to_xml(n['children'], indent + 1))
        out.append('%s</%s>' % (pad, n['type']))
    return out


def esc(s):
    # 注意: XML 属性值会把裸换行/制表符规范化成空格, 必须写成字符引用, 否则丢内容
    return (s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
             .replace('"', '&quot;').replace('\n', '&#10;')
             .replace('\r', '&#13;').replace('\t', '&#9;'))


def unesc(s):
    return (s.replace('&quot;', '"').replace('&lt;', '<').replace('&gt;', '>')
             .replace('&amp;', '&'))


def from_xml(text):
    import xml.etree.ElementTree as ET
    root = ET.fromstring(text)

    def conv(e):
        props = [[p.get('name'), p.get('value', '')] for p in e.findall('property')]
        return {
            'type': e.tag,
            'x': int(e.get('x', 0)), 'y': int(e.get('y', 0)),
            'w': int(e.get('w', 0)), 'h': int(e.get('h', 0)),
            'props': props,
            'children': [conv(c) for c in e if c.tag != 'property'],
        }
    return [conv(root)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('--check', action='store_true', help='原样往返并逐字节比对')
    ap.add_argument('--json', dest='jsonout')
    ap.add_argument('--set-layout', action='append', nargs=2, default=[], metavar=('PATH','X,Y,W,H'))
    ap.add_argument('--set', action='append', default=[], metavar='PATH.KEY=VALUE')
    ap.add_argument('--out')
    ap.add_argument('--to-xml')
    ap.add_argument('--from-xml', action='store_true')
    ap.add_argument('--check-only', action='store_true', help='--from-xml 后只做合法性检查')
    a = ap.parse_args()

    if a.from_xml:
        nodes = from_xml(open(a.file, encoding='utf-8').read())
        blob = serialize(nodes)
        back, pos = parse(blob)
        ok = (pos == len(blob)) and count(back) == count(nodes)
        print('XML -> bin: %d 字节, %d 控件, 解析消耗 %d/%d, %s'
              % (len(blob), count(nodes), pos, len(blob), 'OK' if ok else 'FAIL'))
        if a.out:
            open(a.out, 'wb').write(blob)
            print('已写入', a.out)
        return 0 if ok else 1

    data = open(a.file, 'rb').read()
    nodes, pos = parse(data)
    print('文件   : %s' % a.file)
    print('大小   : %d' % len(data))
    print('控件数 : %d' % count(nodes))
    print('解析消耗: %d/%d %s' % (pos, len(data), 'OK' if pos == len(data) else '尾部未消费!'))

    if a.jsonout:
        json.dump(nodes, open(a.jsonout, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('JSON ->', a.jsonout)

    if a.to_xml:
        open(a.to_xml, 'w', encoding='utf-8').write('\n'.join(to_xml(nodes)) + '\n')
        print('XML  ->', a.to_xml)

    if a.check:
        blob = serialize(nodes)
        d = first_diff(data, blob)
        if d is None:
            print('M1 往返: byte-identical ✅')
        else:
            print('M1 往返: 不一致 ❌')
            describe_diff(data, blob, d)
            return 1

    if a.set_layout or a.set:
        for path, vals in a.set_layout:
            node, _, _ = find_path(nodes, path)
            x, y, w, h = [int(v) for v in vals.split(',')]
            print('改布局 %s: (%d,%d,%d,%d) -> (%d,%d,%d,%d)'
                  % (path, node['x'], node['y'], node['w'], node['h'], x, y, w, h))
            node.update(x=x, y=y, w=w, h=h)
        for spec in a.set:
            left, val = spec.split('=', 1)
            path, key = left.rsplit('.', 1)
            node, _, _ = find_path(nodes, path)
            hit = False
            for p in node['props']:
                if p[0] == key:
                    print('改属性 %s.%s: %r -> %r' % (path, key, p[1], val))
                    p[1] = val
                    hit = True
                    break
            if not hit:
                node['props'].append([key, val])
                print('新增属性 %s.%s = %r' % (path, key, val))
        blob = serialize(nodes)
        back, p2 = parse(blob)
        ok = p2 == len(blob) and count(back) == count(nodes)
        print('M2 重写: %d 字节, 解析消耗 %d/%d, %s' % (len(blob), p2, len(blob), 'OK' if ok else 'FAIL'))
        if a.out:
            open(a.out, 'wb').write(blob)
            print('已写入', a.out)
    return 0


if __name__ == '__main__':
    sys.exit(main())
