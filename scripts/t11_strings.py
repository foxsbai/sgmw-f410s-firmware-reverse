#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t11_strings.py —— 从主固件块提取 AWTK 相关字符串与断言模板

输出：
  docs/analysis/logs/T11-assertions.txt   完整断言（一行一条，含源文件路径）
  docs/analysis/logs/T11-assert-uniq.txt  去重后的断言模板
  docs/analysis/logs/T11-srcfiles.txt     出现的 AWTK 源文件路径统计
  docs/analysis/logs/T11-version-hints.txt 版本/构建线索
"""
import os, re, struct, sys, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_block(path):
    with open(path, 'rb') as f:
        d = f.read()
    off = struct.unpack_from('<I', d, 0x1c)[0]
    size = struct.unpack_from('<I', d, 0x20)[0]
    return d[off:off + size]


def extract(blk, minlen=8):
    """提取可打印串；返回 (字符串, 偏移)"""
    out = []
    for m in re.finditer(rb'[\x20-\x7e]{%d,}' % minlen, blk):
        out.append((m.start(), m.group().decode('ascii', 'replace')))
    return out


CORE_HINTS = ('widget', 'asset', 'theme', 'style', 'canvas', 'window', 'image',
              'font', 'utf8', 'str_', 'object', 'value', 'array', 'timer', 'idle',
              'main_loop', 'event', 'clip', 'path', 'bitmap', 'vgcanvas', 'locale')


def is_awtk_assert(s):
    """AWTK 断言形如 "<path>.c:<line> condition(...) failed!" 或 "assertion failed" """
    if 'condition(' in s or 'assertion failed' in s:
        return True
    if re.search(r'\.(c|h|cc|cpp):\d+', s):
        return True
    return False


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, 'extracted/instrument/v1_09/update.bin')
    blk = load_block(path)
    strs = extract(blk)
    print(f'主固件块 0x40000 起，大小 {len(blk)}，可打印串(>=8) {len(strs)}')

    asrt = [(o, s) for o, s in strs if is_awtk_assert(s)]
    # 去掉明显是反汇编/十六进制噪声的前缀（出现非路径字符的短串）
    asrt = [(o, s) for o, s in asrt if len(s) >= 20]
    print('断言/源路径类串:', len(asrt))

    logs = os.path.join(ROOT, 'docs/analysis/logs')
    os.makedirs(logs, exist_ok=True)
    with open(os.path.join(logs, 'T11-assertions.txt'), 'w') as f:
        for o, s in asrt:
            f.write(f'{o:08x}\t{s}\n')

    # 去重模板（把行号替换成 <N>）
    tmpl = collections.Counter()
    for o, s in asrt:
        t = re.sub(r':\d+', ':<N>', s)
        tmpl[t] += 1
    with open(os.path.join(logs, 'T11-assert-uniq.txt'), 'w') as f:
        for t, c in tmpl.most_common():
            f.write(f'{c:5d}\t{t}\n')
    print('去重模板:', len(tmpl))

    # 源文件名统计
    src = collections.Counter()
    for o, s in asrt:
        for m in re.finditer(r'([A-Za-z0-9_/\\\.\-]+\.(?:c|h|cc|cpp))', s):
            src[m.group(1).replace('\\', '/')] += 1
    with open(os.path.join(logs, 'T11-srcfiles.txt'), 'w') as f:
        for k, v in src.most_common():
            f.write(f'{v:5d}\t{k}\n')
    print('源文件路径:', len(src))

    # 版本线索
    hints = []
    pats = [rb'[Aa][Ww][Tt][Kk][^\x00]{0,40}?[0-9]+\.[0-9]+\.[0-9]+',
            rb'[Tt][Kk]_[A-Z_]*(?:VERSION|VER)[^\x00]{0,40}',
            rb'[0-9]+\.[0-9]+\.[0-9]+[^\x00]{0,20}(?:awtk|AWTK)',
            rb'(?:awtk|AWTK)[^\x00]{0,20}[0-9]+\.[0-9]+',
            rb'[Nn]anoVG[^\x00]{0,40}',
            rb'[Ff]ont[Ss]tash[^\x00]{0,40}',
            rb'stb_truetype[^\x00]{0,40}',
            rb'[Ss]DL[0-9]?\.[0-9]+\.[0-9]+',
            rb'\b[12]\.[5-9]\.[0-9]+\b']
    for p in pats:
        for m in re.finditer(p, blk):
            s = m.group().decode('ascii', 'replace')
            if len(s) >= 5:
                hints.append((m.start(), s))
    seen = set()
    with open(os.path.join(logs, 'T11-version-hints.txt'), 'w') as f:
        for o, s in hints:
            if s in seen:
                continue
            seen.add(s)
            f.write(f'{o:08x}\t{s}\n')
    print('版本线索:', len(seen), '-> logs/T11-version-hints.txt')


if __name__ == '__main__':
    main()
