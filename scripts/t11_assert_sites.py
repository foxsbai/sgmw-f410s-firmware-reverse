#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t11_assert_sites.py —— 还原 AWTK 断言点的 (函数名, 行号, 条件模板)

原理（已用 0xa6500/0xa6694 两处手工反汇编验证）：
  AWTK 的断言宏编译成：
     mov/movw r2, #<__LINE__>
     ldr r1, [pc, #..]      ; __FUNCTION__ 字符串
     ldr r0, [pc, #..]      ; "%s:%d condition(...) failed!" 模板
     blx <func_assert>
  其中 0x4fdf8 为断言输出函数（符号表里有 func_assert）。

输出：
  docs/analysis/logs/T11-assert-sites.txt
    模板偏移 | 函数名 | 行号 | 条件模板
  docs/analysis/logs/T11-assert-sites-by-func.txt
    函数名 | 断言条数 | 行号列表

块内偏移 <-> vaddr 0x20000000+off。
"""
import os
import re
import struct
import sys
import collections

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(ROOT, 'docs/analysis/logs')
BASE = 0x20000000
ASSERT_FN = 0x4fdf8


def load_block(path):
    with open(path, 'rb') as f:
        d = f.read()
    off = struct.unpack_from('<I', d, 0x1c)[0]
    size = struct.unpack_from('<I', d, 0x20)[0]
    return d[off:off + size]


def cstr(blk, vaddr, maxlen=512):
    off = vaddr - BASE
    if off < 0 or off >= len(blk):
        return None
    end = blk.find(b'\0', off, min(len(blk), off + maxlen))
    if end < 0:
        return None
    raw = blk[off:end]
    try:
        s = raw.decode('utf-8')
    except UnicodeDecodeError:
        s = raw.decode('latin1')
    # 固件里断言串末尾带有真实的 '\n'（日志换行），去掉以免破坏 TSV 行
    return s.rstrip('\r\n')


def parse_ldr_pc(op_str):
    """'r1, [pc, #0xcec]' -> ('r1', 0xcec); 支持负偏移"""
    m = re.match(r'(r\d+),\s*\[pc,\s*#(-?0x[0-9a-fA-F]+|-?\d+)\]', op_str)
    if not m:
        return None, None
    reg = m.group(1)
    imm = int(m.group(2), 0)
    return reg, imm


def parse_mov_imm(op_str):
    """'r2, #0xfa' / 'r2, #250' -> (reg, imm)"""
    m = re.match(r'(r\d+),\s*#(-?0x[0-9a-fA-F]+|-?\d+)', op_str)
    if not m:
        return None, None
    return m.group(1), int(m.group(2), 0)


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, 'extracted/instrument/v1_09/update.bin')
    blk = load_block(path)

    md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    md.detail = False
    md.skipdata = True

    sites = []
    window = collections.deque(maxlen=12)
    total_insn = 0
    for ins in md.disasm(blk, 0):
        total_insn += 1
        if ins.mnemonic in ('bl', 'blx') and ins.op_str.strip() == f'#0x{ASSERT_FN:x}':
            # 在窗口内回溯
            line = func_v = tmpl_v = None
            for prev in reversed(window):
                mn, op, a = prev
                if mn.startswith('ldr'):
                    reg, imm = parse_ldr_pc(op)
                    if reg == 'r1' and func_v is None:
                        func_v = a + 8 + imm
                    elif reg == 'r0' and tmpl_v is None:
                        tmpl_v = a + 8 + imm
                elif mn.startswith('mov'):
                    reg, imm = parse_mov_imm(op)
                    if reg == 'r2' and line is None and imm is not None:
                        line = imm
                if func_v is not None and tmpl_v is not None and line is not None:
                    break
            if func_v is not None and tmpl_v is not None and line is not None:
                # 注意：func_v/tmpl_v 目前是“字面量池地址”，需再解引用一次
                try:
                    func_v = struct.unpack_from('<I', blk, func_v)[0]
                    tmpl_v = struct.unpack_from('<I', blk, tmpl_v)[0]
                except struct.error:
                    continue
                tmpl = cstr(blk, tmpl_v)
                func = cstr(blk, func_v)
                if tmpl and func and ('condition(' in tmpl or 'failed!' in tmpl
                                      or 'not satisfied' in tmpl or 'assert' in tmpl):
                    sites.append((tmpl_v - BASE, func, line, tmpl, ins.address))
        window.append((ins.mnemonic, ins.op_str, ins.address))

    # 去重（同一模板+函数+行号可能因编译器复制出现多次）
    seen = set()
    uniq = []
    for off, func, line, tmpl, call in sorted(sites):
        key = (off, func, line)
        if key in seen:
            continue
        seen.add(key)
        uniq.append((off, func, line, tmpl, call))

    print(f'反汇编 {total_insn} 条，断言调用 {len(sites)}，去重后 {len(uniq)}')

    with open(os.path.join(LOGS, 'T11-assert-sites.txt'), 'w', encoding='utf-8') as f:
        f.write('# AWTK 断言点：模板偏移 | 函数名 | 行号 | 条件模板 | 断言调用块偏移\n')
        f.write('# 偏移为块内偏移（+0x40000=文件偏移，+0x20000000=vaddr）\n')
        for off, func, line, tmpl, call in uniq:
            f.write(f'{off:08x}\t{func}\t{line}\t{tmpl}\t{call:06x}\n')

    by_func = collections.defaultdict(list)
    for off, func, line, tmpl, call in uniq:
        by_func[func].append(line)
    with open(os.path.join(LOGS, 'T11-assert-sites-by-func.txt'),
              'w', encoding='utf-8') as f:
        f.write('# 函数名\t断言条数\t行号\n')
        for func in sorted(by_func):
            lines = ','.join(str(x) for x in sorted(set(by_func[func])))
            f.write(f'{func}\t{len(by_func[func])}\t{lines}\n')
    print('输出:', os.path.join(LOGS, 'T11-assert-sites.txt'))
    print('输出:', os.path.join(LOGS, 'T11-assert-sites-by-func.txt'))
    print('函数数:', len(by_func))


if __name__ == '__main__':
    main()
