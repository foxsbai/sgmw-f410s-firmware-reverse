#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t11_api_signatures.py —— 从 AWTK 断言模板反推 API 签名（实参个数）

输入：
  docs/analysis/logs/T11-assert-uniq.txt   (计数<TAB>模板)
  docs/analysis/logs/T11-assertions.txt    (偏移<TAB>原文，用于取固件原文/偏移)

输出：
  docs/analysis/logs/T11-api-signatures.txt
    函数名 | 实参个数 | 固件原文 | 出现次数
  docs/analysis/logs/T11-api-signatures-extra.txt
    非 condition 的 AWTK 断言 / 格式串 / API 名字符串

要点：参数切分必须按括号配对，不能简单 split(',')。
"""
import os
import re
import sys
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(ROOT, 'docs/analysis/logs')

ID_START = re.compile(r'[A-Za-z_]')
ID_CHAR = re.compile(r'[A-Za-z0-9_]')

# 不算“函数”的关键字 / 宏
KEYWORDS = {
    'if', 'while', 'for', 'switch', 'return', 'sizeof', 'condition',
    'assert', 'do', 'else', 'defined', 'case',
}
# 宏（有意思但不是 API），单独归档
MACRO_CALLS = {'WIDGET_IS_INSTANCE_OF', 'WIDGET_IS_INSTANCE_OF_STRICT',
               'max', 'min', 'MAX', 'MIN', 'ARRAY_SIZE', 'TK_MIN', 'TK_MAX'}


def load_templates(path):
    """读取 (count, template)"""
    out = []
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line:
                continue
            m = re.match(r'^\s*(\d+)\t(.*)$', line)
            if not m:
                continue
            out.append((int(m.group(1)), m.group(2)))
    return out


def load_originals(path):
    """偏移 -> 原文，用于给模板找固件原文/偏移"""
    out = []
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line:
                continue
            m = re.match(r'^([0-9a-fA-F]{8})\t(.*)$', line)
            if m:
                out.append((m.group(1), m.group(2)))
    return out


def match_paren(s, i):
    """s[i] == '('，返回匹配 ')' 的下标；处理字符串/字符字面量与转义。"""
    assert s[i] == '('
    depth = 0
    j = i
    n = len(s)
    in_str = False
    in_chr = False
    esc = False
    while j < n:
        c = s[j]
        if in_str:
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == '"':
                in_str = False
        elif in_chr:
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == "'":
                in_chr = False
        else:
            if c == '"':
                in_str = True
            elif c == "'":
                in_chr = True
            elif c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    return j
        j += 1
    return -1


def split_args(inner):
    """按顶层逗号切分实参；inner 不含最外层括号。"""
    args = []
    depth = 0
    cur = []
    i = 0
    n = len(inner)
    in_str = False
    in_chr = False
    esc = False
    while i < n:
        c = inner[i]
        if in_str:
            cur.append(c)
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == '"':
                in_str = False
        elif in_chr:
            cur.append(c)
            if esc:
                esc = False
            elif c == '\\':
                esc = True
            elif c == "'":
                in_chr = False
        else:
            if c == '"':
                in_str = True
                cur.append(c)
            elif c == "'":
                in_chr = True
                cur.append(c)
            elif c in '([{':
                depth += 1
                cur.append(c)
            elif c in ')]}':
                depth -= 1
                cur.append(c)
            elif c == ',' and depth == 0:
                args.append(''.join(cur).strip())
                cur = []
            else:
                cur.append(c)
        i += 1
    tail = ''.join(cur).strip()
    if tail:
        args.append(tail)
    return args


def walk_calls(s):
    """找出字符串里所有 identifier(...) 调用，返回 (name, args, start, end, is_member)。

    对 a->b(...) / a.b(...) 取最后一段名字，并给出 is_member=True。
    """
    calls = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == '"':
            i = skip_str(s, i)
            continue
        if c == "'":
            i = skip_chr(s, i)
            continue
        if ID_START.match(c):
            j = i
            while j < n and ID_CHAR.match(s[j]):
                j += 1
            name = s[i:j]
            # 跳过空白看是否 '('
            k = j
            while k < n and s[k] in ' \t':
                k += 1
            if k < n and s[k] == '(':
                end = match_paren(s, k)
                if end != -1:
                    inner = s[k + 1:end]
                    is_member = (i >= 2 and s[i - 2:i] == '->') or \
                                (i >= 1 and s[i - 1] == '.')
                    calls.append((name, split_args(inner), i, end + 1, is_member))
                    # 递归扫描实参里的嵌套调用（如 condition(foo(...) == RET_OK)）
                    for sub in walk_calls(inner):
                        subname, subargs, sst, sen, submem = sub
                        calls.append((subname, subargs, k + 1 + sst,
                                      k + 1 + sen, submem))
                    i = end + 1
                    continue
            i = j
            continue
        i += 1
    return calls


def skip_str(s, i):
    i += 1
    n = len(s)
    while i < n:
        if s[i] == '\\':
            i += 2
            continue
        if s[i] == '"':
            return i + 1
        i += 1
    return i


def skip_chr(s, i):
    i += 1
    n = len(s)
    while i < n:
        if s[i] == '\\':
            i += 2
            continue
        if s[i] == "'":
            return i + 1
        i += 1
    return i


def main():
    uniq = load_templates(os.path.join(LOGS, 'T11-assert-uniq.txt'))
    originals = load_originals(os.path.join(LOGS, 'T11-assertions.txt'))
    tmpl_off = {}
    for off, s in originals:
        t = re.sub(r':\d+', ':<N>', s)
        tmpl_off.setdefault(t, off)

    # 函数 -> 实参个数 -> 计数
    sig = collections.Counter()
    # 函数 -> 实参个数 -> 代表性模板
    example = {}
    # 模板里所有函数调用（含宏）出现次数
    call_total = 0
    macro_stat = collections.Counter()

    for cnt, tmpl in uniq:
        # 找 condition( ... ) 的实参体（条件里的调用都在其中）
        for name, args, st, en, member in walk_calls(tmpl):
            call_total += 1
            if name in KEYWORDS:
                continue
            if name in MACRO_CALLS or name.isupper():
                macro_stat[name] += cnt
                continue
            sig[(name, len(args))] += cnt
            if (name, len(args)) not in example:
                example[(name, len(args))] = tmpl

    # 输出主表
    out_path = os.path.join(LOGS, 'T11-api-signatures.txt')
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write('# T11 API 签名（来自 AWTK 断言模板 condition(...) 内调用）\n')
        f.write('# 函数名\t实参个数\t固件原文(模板)\t出现次数\t首次块内偏移\n')
        for (name, nargs), cnt in sorted(sig.items(),
                                         key=lambda kv: (-kv[1], kv[0][0], kv[0][1])):
            tmpl = example[(name, nargs)]
            f.write(f'{name}\t{nargs}\t{tmpl}\t{cnt}\t{tmpl_off.get(tmpl, "?")}\n')

    # 额外输出：按函数汇总的参数个数集合
    per_fn = collections.defaultdict(collections.Counter)
    for (name, nargs), cnt in sig.items():
        per_fn[name][nargs] += cnt
    with open(os.path.join(LOGS, 'T11-api-signatures-summary.txt'), 'w', encoding='utf-8') as f:
        f.write('# 函数名\t实参个数分布\t示例次数\n')
        for name in sorted(per_fn):
            dist = ', '.join(f'{n}:{c}' for n, c in sorted(per_fn[name].items()))
            f.write(f'{name}\t{dist}\n')

    print(f'模板 {len(uniq)} 条，调用 {call_total} 个，去重 (函数,实参个数) 后 {len(sig)} 项')
    print(f'宏调用 {len(macro_stat)} 种: ' + ', '.join(f'{k}({v})' for k, v in macro_stat.most_common(10)))
    print('输出:', out_path)

    # 非 condition 的 AWTK 断言 / 格式串
    blk = load_block(os.path.join(ROOT, 'extracted/instrument/v1_09/update.bin'))
    awtk_tokens = ('awtk', 'widget', 'window_manager', 'theme', 'style', 'asset',
                   'canvas', 'font_manager', 'image_manager', 'vgcanvas', 'fscript',
                   'fexpr', 'darray', 'str_', 'wstr_', 'tk_', 'path_', 'locale',
                   'ui_loader', 'bsvg', 'svg', 'gradient',
                   'main_loop', 'lcd', 'emitter', 'rbuffer', 'wbuffer',
                   'line_parser', 'tokenizer', 'text_edit', 'mledit', 'candidates',
                   'scroll_bar', 'slider', 'progress_bar', 'popup', 'dialog',
                   'rich_text', 'slide_indicator', 'layouter', 'native_window',
                   'mem_allocator', 'fontstash', 'nanovg', 'window_')
    noise = ('gcmASSERT', 'gcmERR', 'gcmCHECK', 'gcmVERIFY', 'vgmERROR',
             'VIVANTE', 'vgCreate', 'vgDestroy', 'EasyFlash', 'SFDP', 'JEDEC',
             'MMC', 'mmcsd', 'FATFS', 'FF_', 'lwIP', 'FreeRTOS', 'PNG', 'zlib',
             'JPEG', 'UPDF', 'ROMA', 'js_', 'vTask', 'pxp', ' DDL', 'EEPROM',
             'gco', 'gcHal', 'hwContext', 'EGL_', 'EGL_', 'CIDFont')
    rows_assert = []
    rows_fmt = []
    for m in re.finditer(rb'[\x20-\x7e]{6,}', blk):
        s = m.group().decode('ascii', 'replace')
        a = m.start()
        if 'condition(' in s:
            continue
        if any(x in s for x in noise):
            continue
        low = s.lower()
        if re.search(r'not satisfied\.|-- assertion failed|assert failed at', s):
            rows_assert.append((a, s))
            continue
        if any(x in low for x in awtk_tokens) and ('%' in s or 'tk_sscanf' in s or '[warn]' in s):
            rows_fmt.append((a, s))
    with open(os.path.join(LOGS, 'T11-api-signatures-extra.txt'), 'w', encoding='utf-8') as f:
        f.write('# T11 非 condition 的 AWTK 断言/格式串\n')
        f.write('# 说明：块内偏移（+0x40000 = 文件偏移，+0x20000000 = vaddr）\n\n')
        f.write('## A. 非 condition 的断言/表达式串\n')
        f.write('# 偏移\t原文\n')
        for a, s in rows_assert:
            f.write(f'{a:08x}\t{s}\n')
        f.write('\n## B. AWTK 相关格式串（含 % 或 tk_sscanf/[warn]）\n')
        f.write('# 偏移\t原文\n')
        for a, s in rows_fmt:
            f.write(f'{a:08x}\t{s}\n')
    print('输出:', os.path.join(LOGS, 'T11-api-signatures-extra.txt'),
          f'(A={len(rows_assert)}, B={len(rows_fmt)})')

    # AWTK 符号表（.strtab 风格，供与上游 tag 做符号集合 diff）
    lo, hi = 0x26a000, 0x28a000
    syms = []
    for m in re.finditer(rb'[\x20-\x7e]{3,}', blk[lo:hi]):
        s = m.group().decode('ascii', 'replace')
        if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', s):
            syms.append((lo + m.start(), s))
    with open(os.path.join(LOGS, 'T11-awtk-symbols.txt'), 'w', encoding='utf-8') as f:
        f.write('# 块 0x26a000-0x28a000 内的符号名（该区还混有 FreeRTOS/文件系统等非 AWTK 符号）\n')
        f.write('# 偏移\t符号名\n')
        for a, s in syms:
            f.write(f'{a:08x}\t{s}\n')
    print('输出:', os.path.join(LOGS, 'T11-awtk-symbols.txt'), f'({len(syms)} 条)')


def classify(s):
    if 'assertion failed' in s:
        return 'assert-generic'
    if re.search(r'assert', s, re.I):
        return 'assert'
    if re.search(r'invalid |not support|unsupported', s, re.I):
        return 'invalid'
    if '%' in s:
        return 'format'
    return ''


def load_block(path):
    import struct
    with open(path, 'rb') as f:
        d = f.read()
    off = struct.unpack_from('<I', d, 0x1c)[0]
    size = struct.unpack_from('<I', d, 0x20)[0]
    return d[off:off + size]


if __name__ == '__main__':
    main()
