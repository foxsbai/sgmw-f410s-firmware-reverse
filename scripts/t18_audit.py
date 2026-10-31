#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t18_audit.py —— 全局一致性审计（机械核对）

输出:
  docs/analysis/logs/T18-audit-raw.txt   每条关键事实在 docs/ 里的出现位置
  stdout                                 摘要：悬空 U-xx、状态不一致、过时标记计数
"""
import os
import re
import sys
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, 'docs')

# (事实名, 正则) —— 只负责"定位出现位置"，正确与否由审计者判断
FACTS = [
    ('UPDF 魔数/版本', r'UPDF'),
    ('BANI 偏移', r'0x3C0000|0x3c0000'),
    ('ROMA 偏移', r'0x4C0000|0x4c0000'),
    ('ROMA 对齐', r'32 字节对齐|64 字节对齐|align64|32 对齐|64 对齐'),
    ('CRC 算法', r'CRC-32/MPEG-2|04C11DB7'),
    ('修复顺序', r'BANI\s*→\s*ROMA\s*→\s*UPDF|BANI\s*->\s*ROMA'),
    ('AWTK 版本', r'1\.7[–\-]1\.8|1\.5\.x|AWTK 版本'),
    ('UI magic', r'0x11221212'),
    ('widget_desc 48B', r'48 字节|type\[32\]'),
    ('仪表 SoC', r'AMT630HV100'),
    ('车机 SoC', r'MT8666P|MT6771'),
    ('主题包性质', r'RRO'),
    ('主题包数量', r'13 对|15 个|15 对|13\+13'),
    ('INSTRUMENT_THEME', r'INSTRUMENT_THEME|0x21405139'),
    ('CAN 0x53F', r'0x53F|0x53f'),
    ('update_config 大小写', r'fastjson|equalsIgnoreCase|TimeNeeded'),
    ('partNumber 首项', r'partNumber\[0\]|"\*"'),
    ('mcuapp 编码', r'非压缩|既不是压缩|H1\s*=\s*4\.49'),
    ('ROMA 文件数', r'846|558'),
    ('UI 往返', r'byte-identical|10/10'),
]


def iter_docs():
    for base, _, files in os.walk(DOCS):
        for f in files:
            if f.endswith('.md'):
                yield os.path.join(base, f)



# ---------------------------------------------------------------- 单点事实审计

HEX_RX = re.compile(r'0x[0-9A-Fa-f]{4,}')


def _hex_set(text):
    return {m.group(0).upper() for m in HEX_RX.finditer(text)}


def single_fact_audit(docs):
    """找出「文档里只出现一次、且脚本/日志里也没有」的十六进制常量。

    这类值没有交叉验证，也查不到支撑，最容易是手算/笔误（T18 的 0x20258400 就是）。
    """
    occ = collections.defaultdict(list)      # 值 -> [(relpath, lineno)]
    for p in docs:
        rel = os.path.relpath(p, ROOT)
        for i, ln in enumerate(open(p, encoding='utf-8', errors='replace'), 1):
            for m in HEX_RX.finditer(ln):
                occ[m.group(0).upper()].append((rel, i))

    support = set()
    for sub in ('scripts', 'docs/analysis/logs'):
        base = os.path.join(ROOT, sub)
        if not os.path.isdir(base):
            continue
        for root, _, files in os.walk(base):
            for f in files:
                try:
                    support |= _hex_set(open(os.path.join(root, f), encoding='utf-8',
                                             errors='replace').read())
                except Exception:
                    pass

    singles = []
    for val, places in occ.items():
        files = {f for f, _ in places}
        if len(places) == 1 and len(files) == 1 and val not in support:
            singles.append((val, places[0][0], places[0][1]))
    singles.sort()
    return singles, len(occ), len(support)



def main():
    docs = sorted(iter_docs())
    lines = []
    lines.append('T18 审计原始数据：关键事实出现位置')
    lines.append('')
    for name, pat in FACTS:
        rx = re.compile(pat, re.I if name in ('UPDF 魔数/版本', '主题包性质') else 0)
        hits = []
        for p in docs:
            for i, ln in enumerate(open(p, encoding='utf-8', errors='replace'), 1):
                if rx.search(ln):
                    hits.append((os.path.relpath(p, ROOT), i, ln.strip()[:160]))
        lines.append(f'## {name}  ({len(hits)} 处)')
        for f, i, t in hits:
            lines.append(f'  {f}:{i}: {t}')
        lines.append('')

    # --- 悬空 U-xx ---
    defined = {}
    un = os.path.join(DOCS, 'UNKNOWNS.md')
    for ln in open(un, encoding='utf-8'):
        m = re.match(r'## (U-\d+)', ln)
        if m:
            defined[m.group(1)] = ln.strip()
    referenced = collections.defaultdict(set)
    for p in docs:
        txt = open(p, encoding='utf-8', errors='replace').read()
        for m in re.finditer(r'\bU-(\d+)\b', txt):
            referenced['U-%s' % m.group(1)].add(os.path.relpath(p, ROOT))
    dangling = {k: v for k, v in referenced.items() if k not in defined}

    # --- 状态一致性：UNKNOWNS 汇总表 vs 章节标题 ---
    status_bad = []
    table = {}
    for ln in open(un, encoding='utf-8'):
        m = re.match(r'\| (U-\d+) \| [^|]+ \| ([^|]+) \|', ln)
        if m:
            table[m.group(1)] = m.group(2).strip()
    for k, title in defined.items():
        st_title = '✅' if '✅' in title else ('🟡' if '🟡' in title else ('🔴' if '🔴' in title else '?'))
        st_table = table.get(k, '')
        if st_title == '✅' and not st_table.startswith('✅'):
            status_bad.append(f'{k}: 标题已解，汇总表仍写 {st_table!r}')
        if st_title in ('🟡', '🔴') and st_table.startswith('✅'):
            status_bad.append(f'{k}: 标题未解，汇总表写 {st_table!r}')

    # --- 过时标记计数 ---
    marks = collections.Counter()
    for p in docs:
        txt = open(p, encoding='utf-8', errors='replace').read()
        for w in ('更正', '推翻', '作废', '旧结论', '勘误'):
            c = txt.count(w)
            if c:
                marks[(os.path.relpath(p, ROOT), w)] = c

    out = os.path.join(ROOT, 'docs/analysis/logs')
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'T18-audit-raw.txt'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')

    print('文档数:', len(docs))
    print('UNKNOWNS 定义条目:', len(defined), sorted(defined, key=lambda x: int(x[2:])))
    print('悬空 U-xx 引用:', dangling or '无')
    print('状态不一致:', status_bad or '无')
    singles, nval, nsup = single_fact_audit(docs)
    print('十六进制常量总数:', nval, ' 脚本/日志中出现的:', nsup)
    print('单点且无脚本支撑的值:', len(singles))
    for v, f, i in singles[:40]:
        print(f'  {v}  {f}:{i}')
    with open(os.path.join(ROOT, 'docs/analysis/logs/T18-single-facts.txt'), 'w',
              encoding='utf-8') as fo:
        fo.write('值\t文件:行\n')
        for v, f, i in singles:
            fo.write(f'{v}\t{f}:{i}\n')

    print('带更正类字样的文档:')
    for (f, w), c in sorted(marks.items(), key=lambda x: -x[1])[:15]:
        print(f'  {f}: {w}×{c}')


if __name__ == '__main__':
    main()
