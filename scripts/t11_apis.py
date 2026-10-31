#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t11_apis.py —— T11: 特定 AWTK API 的存在性与调用约定（本地静态分析，不联网）

原理
----
本固件中 AWTK 的断言/返回宏展开为
    if (!(cond)) { log_error("%s:%d condition(" #cond ") failed!\n",
                             __FUNCTION__, __LINE__); ... }
证据链：
  1) 每个"含断言的函数"在常量区留下裸函数名(__FUNCTION__)；
     断言消息串原文含被检查的完整调用表达式；
  2) 代码里 ldr r1,=__FUNCTION__ / ldr r0,=消息串 / blx log_impl，
     据此把 裸名 -> 字面量槽 -> ldr 用户 -> 函数入口 串起来；
  3) 断言消息串的 ldr 用户所在函数 == 断言所在函数，其 r1 字面量即该函数名；
  4) 断言条件里的调用 f(...) 一般编译为 `bl f; cmp r0,#0; bCC`，
     由此可直接得到 f 的真实地址（只对紧邻模式采信）。

参数个数推断：
  - 源级：断言消息串里的调用表达式（最可靠，直接是源码实参文本）；
  - 反汇编：函数序言里 r0-r3 的读前写 + 入栈参数 [sp, #>=frame_base]；
  - 调用点：直接 BL 调用点前后 r0-r3 / 栈实参的装载。

输出 docs/analysis/logs/T11-apis.txt
"""
import os
import re
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
from capstone.arm import ARM_OP_MEM

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 0x20000000
BLOCK_OFF = 0x40000

TARGETS = [
    'theme_set_theme_data', 'theme_find_style', 'widget_get_window_theme',
    'widget_set_theme', 'assets_manager_build_asset_filename',
    'assets_manager_set_theme', 'assets_manager_set_res_root',
    'image_manager_set_theme', 'ui_loader_bin', 'ui_loader_xml',
    'ui_loader_json', 'tk_init', 'tk_run',
]
PREFIXES = ['widget_animator_', 'window_animator_', 'locale_info_']

# 断言条件里出现、但本身可能没有断言的函数：从断言表达式取证据
EXTRA_CALL_NAMES = ['locale_info_set', 'widget_get_window_theme', 'widget_set_theme',
                    'theme_set_theme_data', 'image_manager_set_theme',
                    'assets_manager_set_theme', 'assets_manager_set_res_root',
                    'system_info_init', 'tk_init_internal', 'tk_mem_init_stage2',
                    'platform_prepare', 'theme_set', 'image_manager_set',
                    'theme_default_create']

RELATED = [
    'ui_loader_load', 'ui_loader_load_default', 'ui_loader_load_xml',
    'ui_loader_load_widget_with_parent', 'theme_default_create',
    'theme_get_style_type', 'theme_destroy', 'assets_manager_get_res_root',
    'image_manager_set_assets_manager', 'image_manager_set', 'theme_set',
    'locale_info_set', 'locale_info_tr',
    'tk_init_internal', 'main_loop_run', 'main_loop_init',
    'widget_set_theme', 'widget_get_theme', 'theme_set_theme',
    'assets_manager_set_res_root', 'ui_loader_bin', 'ui_loader_json',
    'ui_loader_xml', 'tk_run', 'UI_DATA_MAGIC', 'window_animator_set',
    'widget_animator_manager_set',
]


def load_block(path):
    d = open(path, 'rb').read()
    size = struct.unpack_from('<I', d, 0x20)[0]
    return d[BLOCK_OFF:BLOCK_OFF + size], size


class Img:
    def __init__(self, blk):
        self.b = blk
        self.md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
        self.md.detail = True
        self._call_map = None

    def call_map(self):
        """一次扫描建立 BL/BLX 目标 -> 调用点(块内偏移) 映射"""
        if self._call_map is None:
            cm = {}
            for ua in range(0, len(self.b) - 3, 4):
                w = struct.unpack_from('<I', self.b, ua)[0]
                t = self.bl_target(ua, w)
                if t is not None:
                    cm.setdefault(t, []).append(ua)
            self._call_map = cm
        return self._call_map

    # ---------- 基础扫描 ----------
    def dis(self, off, n):
        return list(self.md.disasm(self.b[off:off + n], BASE + off))

    def cstr(self, off, n=260):
        return self.b[off:off + n].split(b'\x00')[0].decode('ascii', 'replace')

    def find_literals(self, val):
        raw = struct.pack('<I', val)
        out, i = [], self.b.find(raw)
        while i >= 0:
            if i % 4 == 0:
                out.append(i)
            i = self.b.find(raw, i + 1)
        return out

    def ldr_users(self, lit):
        hits = []
        for ua in range(max(0, lit - 8 - 0xffc) & ~3, lit - 7, 4):
            w = struct.unpack_from('<I', self.b, ua)[0]
            if (w & 0x0fff0000) == 0x059f0000 and ua + 8 + (w & 0xfff) == lit:
                hits.append((ua, (w >> 12) & 0xf))
        return hits

    def is_push_lr(self, off):
        if off < 0 or off + 4 > len(self.b):
            return False
        w = struct.unpack_from('<I', self.b, off)[0]
        return (w & 0xffff0000) == 0xe92d0000 and (w & 0x4000) != 0

    def func_start(self, addr, limit=0x4000):
        i = addr & ~3
        stop = max(0, i - limit)
        while i > stop:
            if self.is_push_lr(i):
                return i
            i -= 4
        return None

    def bl_target(self, ua, w):
        if (w >> 24) in (0xeb, 0xfa, 0xfb):
            imm = w & 0xffffff
            if imm & 0x800000:
                imm -= 0x1000000
            return (ua + 8 + (imm << 2)) & 0xffffffff
        return None

    def calls_to(self, target):
        return self.call_map().get(target, [])

    def prev_bl(self, ua, back=0x120, skip=None):
        for i in range(ua - 4, max(0, ua - back) - 1, -4):
            w = struct.unpack_from('<I', self.b, i)[0]
            t = self.bl_target(i, w)
            if t is not None and t != skip:
                return i, t
        return None, None

    def literal_of_ldr(self, ins):
        """解析 ldr rX,[pc,#imm] 指向的字面量内容与字符串"""
        if not ins.mnemonic.startswith('ldr') or '[pc' not in ins.op_str:
            return None
        try:
            imm = int(ins.op_str.split('#')[1].split(']')[0], 0)
        except Exception:
            return None
        va = ins.address + 8 + imm
        off = va - BASE
        if not (0 <= off <= len(self.b) - 4):
            return None
        val = struct.unpack_from('<I', self.b, off)[0]
        s = None
        if BASE <= val < BASE + len(self.b):
            s = self.cstr(val - BASE)
        return off, val, s

    # ---------- 断言上下文 ----------
    def log_context(self, fmt_ldr_ua):
        """从 ldr r0,=消息串 往前找 ldr r1,=__FUNCTION__，返回 (函数名, 行号)"""
        name = None
        line = None
        for ins in self.dis(max(0, fmt_ldr_ua - 0x40), 0x40):
            if ins.address - BASE >= fmt_ldr_ua:
                break
            if ins.mnemonic.startswith('ldr') and ins.op_str.startswith('r1,'):
                lit = self.literal_of_ldr(ins)
                if lit and lit[2]:
                    name = lit[2]
            if ins.mnemonic.startswith('mov') and ins.op_str.startswith('r2, #'):
                try:
                    line = int(ins.op_str.split('#')[1], 0)
                except Exception:
                    pass
        return name, line

    def condition_call(self, fmt_ldr_ua):
        """在消息串 ldr 之前找 `bl f; cmp r0,#0; bCC` 模式，返回 (bl_ua, target)"""
        for i in range(fmt_ldr_ua - 4, max(0, fmt_ldr_ua - 0x100) - 1, -4):
            w = struct.unpack_from('<I', self.b, i)[0]
            t = self.bl_target(i, w)
            if t is None:
                continue
            nxt = self.dis(i + 4, 0x10)
            pat = [x.mnemonic for x in nxt]
            ops = [x.op_str for x in nxt]
            if any(m.startswith('cmp') and o.startswith('r0, #0') for m, o in zip(pat, ops)):
                return i, t
        return None, None

    # ---------- 参数推断 ----------
    def infer_sig(self, entry, K=80):
        insns = self.dis(entry, K * 4 + 0x80)[:K]
        if not insns:
            return None
        pushed = 0
        saved = []
        base = None
        i0 = insns[0]
        if i0.mnemonic in ('push', 'stmdb') and '{' in i0.op_str:
            body = i0.op_str[i0.op_str.find('{') + 1:i0.op_str.find('}')]
            saved = [x.strip() for x in body.split(',') if x.strip()]
            pushed = len(saved)
            base = pushed * 4
        if base is None:
            base = 0
        first = {r: 'unused' for r in ('r0', 'r1', 'r2', 'r3')}
        written = set()
        stack_idx = set()
        for ins in insns:
            if ins.mnemonic in ('sub', 'subs') and ins.op_str.replace(' ', '').startswith('sp,sp,'):
                try:
                    imm = int(ins.op_str.split('#')[1].split(',')[0], 0)
                    base += imm
                except Exception:
                    pass
            is_call = ins.mnemonic in ('bl', 'blx', 'bx')
            is_stackop = ins.mnemonic in ('push', 'pop', 'stmdb', 'ldmia', 'stm', 'ldm',
                                          'stmia', 'ldmdb', 'stmfd', 'ldmfd')
            reads, wr = ins.regs_access()
            rd = {self.md.reg_name(r) for r in reads}
            wrs = {self.md.reg_name(r) for r in wr}
            if not is_call:
                for r in ('r0', 'r1', 'r2', 'r3'):
                    if not is_stackop and r in rd and first[r] == 'unused' and r not in written:
                        first[r] = 'read'
                    if r in wrs:
                        written.add(r)
                        if first[r] == 'unused':
                            first[r] = 'written'
            if ins.mnemonic.startswith('ldr'):
                for op in ins.operands:
                    if op.type == ARM_OP_MEM and op.mem.base and self.md.reg_name(op.mem.base) == 'sp':
                        if op.mem.disp >= base:
                            stack_idx.add(4 + (op.mem.disp - base) // 4)
            # 到函数返回点即停止, 避免把下一个函数当成当前函数继续扫描
            if ins.mnemonic in ('pop', 'ldmia', 'ldmfd', 'ldm') and 'pc' in ins.op_str:
                break
            if ins.mnemonic == 'bx' and 'lr' in ins.op_str:
                break
            if ins.mnemonic in ('mov', 'movs') and ins.op_str.replace(' ', '') == 'pc,lr':
                break
        regparams = [r for r in ('r0', 'r1', 'r2', 'r3') if first[r] == 'read']
        return {
            'saved': saved, 'pushed': pushed, 'frame': base,
            'regparams': regparams, 'stackparams': sorted(stack_idx),
            'n_est': len(regparams) + len(stackidx_span(stack_idx)),
        }


def stackidx_span(idx):
    if not idx:
        return []
    return list(range(4, max(idx) + 1))


def all_strings(im, minlen=4):
    return [(m.start(), m.group().decode('ascii', 'replace'))
            for m in re.finditer(rb'[\x20-\x7e]{%d,}' % minlen, im.b)]


def parse_call_args(expr, pos):
    """expr[pos] 是函数名后的 '('；返回 (参数个数, 参数列表, 结束位置)"""
    depth, args, cur = 0, [], []
    for k in range(pos, len(expr)):
        ch = expr[k]
        if ch == '(':
            depth += 1
            if depth == 1:
                continue
        elif ch == ')':
            depth -= 1
            if depth == 0:
                if ''.join(cur).strip():
                    args.append(''.join(cur).strip())
                return len(args), args, k
        if depth == 1 and ch == ',':
            args.append(''.join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    return None, None, None


def call_depth(expr, pos):
    d = 0
    for ch in expr[:pos]:
        if ch == '(':
            d += 1
        elif ch == ')':
            d -= 1
    return d


def collect_assert_calls(im):
    """扫描断言消息串，抽取所有 foo(...) 调用。返回 dict"""
    pat = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*\(')
    out = []
    for off, s in all_strings(im, 12):
        if 'condition(' not in s and 'failed!' not in s:
            continue
        for m in pat.finditer(s):
            name = m.group(1)
            if name in ('condition', 'sizeof', 'defined'):
                continue
            n, args, end = parse_call_args(s, m.end() - 1)
            if n is None:
                continue
            depth = call_depth(s, m.start())
            ci = s.find('condition(')
            if ci >= 0 and m.start() > ci:
                depth -= 1  # 去掉 condition( 自身的括号层级
            out.append({
                'str_off': off, 'name': name, 'nargs': n,
                'args': args, 'expr': s[:240], 'depth': depth,
            })
    return out


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, 'extracted/instrument/v1_09/update.bin')
    blk, size = load_block(path)
    im = Img(blk)
    strs = all_strings(im, 4)
    exact = sorted({s for _, s in strs if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', s)})
    calls = collect_assert_calls(im)
    call_names = {c['name'] for c in calls}

    L = []
    W = L.append

    W('# T11: 特定 AWTK API 的存在性与调用约定')
    W(f'# 对象: extracted/instrument/v1_09/update.bin 主固件块 @0x{BLOCK_OFF:x}, '
      f'{size} B; vaddr = 0x{BASE:08x} + 块内偏移')
    W('# 工具: scripts/t11_apis.py + capstone 5.0.7 (ARM/A32); 全程本地静态分析, 未联网')
    W('# 标注: [实测]=二进制/字符串直接可见; [推测]=由模式推断, 需版本比对确认')
    W('')

    # ================= 0. 结论 =================
    W('=' * 78)
    W('## 0. 结论摘要')
    W('=' * 78)
    W('')
    W('### 0.1 存在性 (实测)')
    W('''本固件 AWTK 断言宏使用 __FUNCTION__ (不是 __FILE__) 作为 "%s:%d" 的 %s 实参,
因此常量区里的裸函数名就是"函数是否被编译进来"的直接证据。逐项结论:

[存在] theme_set_theme_data     入口 0x2017b17c  2 参数 (theme, data)
[存在] theme_find_style         入口 0x2017af90  4 参数 (theme, widget_type, name, state)
                               返回 style_t* (非 ret_t), 见 §6
[存在] widget_get_window_theme  入口 0x2014f390  3 参数 (widget, win_theme*, default_theme*)
                               该函数体无断言故无裸名; 3 处调用点实测 3 实参;
                               内部属性名为 "theme_obj"/"default_theme_obj" (见 §9 P10)
[存在] assets_manager_build_asset_filename 入口 0x200a6308  8 参数
       (am, path, size, theme, ratio, subpath, name, extname)
[存在] assets_manager_set_theme 入口 0x200a729c  2 参数 (am, theme)  [实测: 调用点 r0/r1]
[存在] tk_init                  入口 0x2016654c  5 参数
       (w, h, app_type, app_name, app_root)  [实测: r0-r3 + 第5参数在 [sp,#0x18]]
[不存在] widget_set_theme        零字符串、零断言引用;
       但全局 setter 存在: theme_set(theme_default_create(NULL)) (1 参数),
       theme_default_create(data) (1 参数) —— 见 §4.1
[不存在] assets_manager_set_res_root  零字符串 (但 assets_manager_get_res_root 存在, 1 参数)
[不存在] image_manager_set_theme      零字符串; 全局 setter 存在:
       image_manager_set(image_manager_create()) (1 参数) (见 §4.1)
       image_manager_set_assets_manager (存在)
[不存在] ui_loader_bin           零字符串; 同名"二进制 UI 加载"改由
       ui_loader_load_default (存在) / ui_loader_load (存在) 承担;
       实测 "magic == UI_DATA_MAGIC" 断言所在函数就是 ui_loader_load_default
       (vaddr 0x201c2bb8), 即 .bin 魔数 0x11221212 由该函数校验 (见 §7)
[不存在] ui_loader_json          零字符串、无 ui_loader_json.c 源路径 ->
       本镜像未链接 JSON 加载器 (源码里是否还有该文件需版本比对)
[仅文件] ui_loader_xml           函数名不存在; 但源路径 ...\\ui_loader_xml.c 存在,
       函数 ui_loader_load_xml 存在 -> XML 加载器编译进去了, 只是不叫 ui_loader_xml
[不存在] tk_run                  零字符串; 但 main_loop_init / main_loop_run 存在 (见 §7)

注意: 本镜像是链接产物。若构建使用 --gc-sections, 未被引用的函数会被整段丢弃,
      此时"字符串不存在"只能证明"未链接进本镜像", 不能单独证明"源码中不存在"。
      对本任务最硬的一条是 ui_loader_bin: 既然本机确实加载 .bin UI, 而镜像里
      承担该职责的是 ui_loader_load_default(含 magic==UI_DATA_MAGIC 断言),
      可判定本版本中"二进制加载器"不叫 ui_loader_bin。其余"不存在"项按 [推测] 处理。
''')
    W('### 0.2 通配组 (widget_animator_* / window_animator_* / locale_info_*)')
    W('''前缀组成员均在 §2/§3 逐条列出地址与参数。要点 [实测]:
  widget_animator_init(animator, widget, duration, delay, easing)  = 5 参数 (源码断言原文)
  widget_animator_create(widget, params)                           = 2 参数 (源码断言原文)
  window_animator_factory_create()                                 = 0 参数 (源码断言原文)
  widget_animator_manager_create()                                 = 0 参数 (源码断言原文)
  locale_info_create(NULL, NULL)                                   = 2 参数 (源码断言原文)
  locale_info_set(locale_info_create(NULL, NULL))                  = 1 参数 (源码断言原文)
  window_animator_factory_set(window_animator_factory_create())    = set 1 参数 / create 0 参数
  widget_animator_manager_set(widget_animator_manager_create())    = set 1 参数 / create 0 参数
  (以上 set 函数本身无断言裸名, 但断言消息串原文可见其 1 实参调用)
''')
    W('')

    # ================= 1. 方法 =================
    W('=' * 78)
    W('## 1. 方法与证据链')
    W('=' * 78)
    W('''A. 裸名 -> 函数入口:
   常量区字符串 "foo" 的 vaddr V=0x20000000+off; 在镜像中找 4 字节字面量槽 == V;
   找读取该槽的 `ldr r1,[pc,#imm]` (断言宏的 __FUNCTION__ 实参); 自该处向前
   找最近的 `push {..,lr}` 即函数入口。§2 列出完整 xref 链。
B. 断言消息串 -> 条件调用:
   断言宏消息串 `%s:%d condition(f(a,b) == RET_OK) failed!` 的地址被
   `ldr r0,[pc,#imm]` 装载; 代码形态为 `bl f; cmp r0,#0; bCC; bl log_get_level;
   ...; ldr r1,=__FUNCTION__; ldr r0,=消息串; blx log_impl`。
   因此从消息串 ldr 往前找 `bl + cmp r0,#0` 即可定位 f 的真实地址 (§4.1)。
   (仅当调用紧邻条件判断时采信; 复杂表达式不采信, 以裸名地址为准)
C. 参数个数:
   - 源级: 断言消息串里的实参文本 (最可信);
   - 序言: 函数入口 r0-r3 "读前写" + `ldr rX,[sp,#>=frame]` 的栈参数;
   - 调用点: 直接 BL 前后 r0-r3 与 [sp,#k] 装载。
   本库为优化构建(寄存器分配 + 内联), 无断言的函数只能靠序言/调用点推断, 置信度标 [推测];
   但被调用点的显式寄存器装载通常可靠。
''')
    W('')

    # ================= 2. 存在性总表 =================
    names = list(TARGETS)
    for p in PREFIXES:
        names += [s for s in exact if s.startswith(p)]
    names += [n for n in EXTRA_CALL_NAMES if n not in names]
    names += [n for n in RELATED if n in exact and n not in names]
    seen = set()
    names = [n for n in names if not (n in seen or seen.add(n))]

    def name_hits(name):
        if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name):
            pat = re.compile(r'(?<![A-Za-z0-9_])' + re.escape(name) + r'(?![A-Za-z0-9_])')
            return [(o, s) for o, s in strs if pat.search(s)]
        return [(o, s) for o, s in strs if name in s]

    W('=' * 78)
    W('## 2. 存在性总表（名字 / 裸名 / 断言中出现 / 判定）')
    W('=' * 78)
    W('名字\t裸__FUNCTION__串\t断言消息中出现\t判定')
    for n in names:
        bare = [o for o, s in strs if s == n]
        inmsg = [o for o, s in name_hits(n) if s != n]
        if bare:
            verdict = '存在(有断言)'
        elif inmsg or n in call_names:
            verdict = '存在(无断言/仅被调用)' if n in call_names else '仅出现在文本/路径'
        else:
            verdict = '不存在'
        W(f'{n}\t{",".join("0x%06x" % o for o in bare) or "-"}\t'
          f'{len(inmsg)}\t{verdict}')
    W('')

    # ================= 3. 裸名 xref -> 入口 =================
    W('=' * 78)
    W('## 3. 裸名 -> 字面量槽 -> ldr 用户 -> 函数入口（实测 xref 链）')
    W('=' * 78)
    W('名字\t名字串\t槽\tldr用户(vaddr)\t入口(vaddr)\t入口前4B\t直接BL调用点数')
    entry_of = {}
    xref_rows = []
    for n in names:
        bare = [(o, s) for o, s in strs if s == n]
        for so, _ in bare:
            for lit in im.find_literals(BASE + so):
                for ua, rd in im.ldr_users(lit):
                    fs = im.func_start(ua)
                    if fs is None:
                        continue
                    entry_of.setdefault(n, set()).add(fs)
                    ncalls = len(im.calls_to(fs))
                    prev = blk[max(0, fs - 4):fs].hex() if fs >= 4 else '-'
                    W(f'{n}\t0x{so:06x}\t0x{lit:06x}\t0x{BASE+ua:08x}\t'
                      f'0x{BASE+fs:08x}\t{prev}\t{ncalls}')
    W('')
    W('注: 入口前 4B 为 00000000 / pop{..pc} / bx lr / 函数外数据 时入口边界可信;')
    W('    直接 BL 调用点数为 0 的函数可能是回调/虚表函数 (经函数指针调用)。')
    W('')

    # ================= 4. 断言调用表达式与条件调用解析 =================
    W('=' * 78)
    W('## 4. 断言证据')
    W('=' * 78)
    W('### 4.1 断言消息串中的调用表达式（源级实参个数，直接可读）')
    W('函数\t消息串\t实参个数\t参数原文\t嵌套深度\t所在函数')
    bare_names = {n for n in names if any(s == n for _, s in strs)}
    rev_entry = {}
    for n, fss in entry_of.items():
        for fs in fss:
            rev_entry.setdefault(fs, n)

    def ctx_name(ua):
        nm, _ = im.log_context(ua)
        if nm:
            return nm
        fs = im.func_start(ua)
        return rev_entry.get(fs, '-')

    interesting = set(names) | set(EXTRA_CALL_NAMES)
    for c in calls:
        if c['name'] not in interesting:
            continue
        ctx = None
        for lit in im.find_literals(BASE + c['str_off']):
            for ua, rd in im.ldr_users(lit):
                if rd == 0:
                    ctx = ctx_name(ua)
                    if ctx and ctx != '-':
                        break
            if ctx and ctx != '-':
                break
        W(f"{c['name']}\t0x{c['str_off']:06x}\t{c['nargs']}\t"
          f"({', '.join(c['args'])})\t{c['depth']}\t{ctx or '-'}")
    W('')
    W('### 4.2 条件调用的真实地址（`bl f; cmp r0,#0` 紧邻模式，实测）')
    W('函数\t消息串\t调用点BL(vaddr)\t被调函数地址(vaddr)\t被调入口(vaddr)\t断言所在函数\t采信')
    cond_resolved = {}
    for c in calls:
        if c['name'] not in interesting or c['depth'] != 0:
            continue
        for lit in im.find_literals(BASE + c['str_off']):
            for ua, rd in im.ldr_users(lit):
                if rd != 0:
                    continue
                bl_ua, tgt = im.condition_call(ua)
                if bl_ua is None:
                    continue
                fs = im.func_start(tgt)
                if c['name'] not in bare_names:
                    fs = tgt   # 无断言/无裸名的函数, 调用目标即入口
                nm = ctx_name(ua)
                if c['name'] in entry_of:
                    trust = tgt in entry_of[c['name']]
                else:
                    trust = True
                    entry_of.setdefault(c['name'], set()).add(tgt)
                if trust:
                    cond_resolved.setdefault(c['name'], set()).add((tgt, fs))
                W(f"{c['name']}\t0x{c['str_off']:06x}\t0x{BASE+bl_ua:08x}\t"
                  f"0x{BASE+tgt:08x}\t0x{BASE+fs:08x}\t{nm or '-'}\t"
                  f"{'采信' if trust else '不采信(与裸名入口不符, 可能命中了中间的BL)'}")
    W('')
    W('注: 若 f 的返回被存入变量再判断，此模式可能命中的是更早的 BL，故上表只作佐证；')
    W('    最终参数个数以 §3 裸名入口 + §5 序言/调用点为准。')
    W('')

    # ================= 5. 函数签名表 =================
    W('=' * 78)
    W('## 5. 函数入口与参数推断（序言实测: r0-r3 读前写 + 栈参数）')
    W('=' * 78)
    W('函数\t入口(vaddr)\t保存寄存器\t帧基\t寄存器参数\t栈参数索引\t序言下界\t直接BL数\t确认参数数(证据)')
    VERIFIED = {
        'theme_set_theme_data': (2, '序言 + §6.1 调用点 r0/r1'),
        'theme_find_style': (4, '序言 r0-r3 全用 + 6 处调用点 4 实参 + 返回 style_t*'),
        'widget_get_window_theme': (3, '3 处调用点 r0/r1/r2 + 断言原文 3 实参'),
        'assets_manager_build_asset_filename': (8, '断言原文 8 实参 + 调用点 4 reg + 4 stack'),
        'assets_manager_set_theme': (2, '§6.1 调用点 r0=am, r1=theme'),
        'tk_init': (5, '序言 r0-r3 + 栈参1, §6.1 调用点一致'),
        'widget_animator_init': (5, '断言原文 5 实参'),
        'widget_animator_create': (2, '断言原文 2 实参'),
        'widget_animator_manager_create': (0, '断言原文 0 实参'),
        'window_animator_factory_create': (0, '断言原文 0 实参'),
        'locale_info_create': (2, '断言原文 locale_info_create(NULL, NULL)'),
        'locale_info_set': (1, '断言原文 1 实参; 叶函数 0x20107ae0'),
        'theme_default_create': (1, '断言原文 theme_default_create(NULL)'),
        'theme_set': (1, '断言原文 theme_set(theme_default_create(NULL))'),
        'image_manager_set': (1, '断言原文 image_manager_set(image_manager_create())'),
        'tk_init_internal': (0, '断言原文 tk_init_internal()'),
        'platform_prepare': (0, '断言原文 platform_prepare()'),
        'tk_mem_init_stage2': (0, '断言原文 tk_mem_init_stage2()'),
    }
    sig_rows = {}
    for n in sorted(set(names)):
        for fs in sorted(entry_of.get(n, ())):
            sig = im.infer_sig(fs)
            if not sig:
                continue
            sig_rows[(n, fs)] = sig
            v = VERIFIED.get(n)
            vtxt = f'{v[0]} ({v[1]})' if v else '-'
            W(f"{n}\t0x{BASE+fs:08x}\t{','.join(sig['saved']) or '-'}\t"
              f"0x{sig['frame']:x}\t{','.join(sig['regparams']) or '-'}\t"
              f"{sig['stackparams'] or '-'}\t{sig['n_est']}\t{len(im.calls_to(fs))}\t{vtxt}")
    W('')
    W('说明: "序言下界" = 读前写寄存器参数量 + 最大栈参索引跨度; 优化构建下只是下界。')
    W('      "确认参数数" 来自源码断言原文和/或调用点实测, 是本任务的最终结论。')
    W('')

    # ================= 6. 关键函数反汇编 =================
    W('=' * 78)
    W('## 6. 关键函数反汇编节选（实测）')
    W('=' * 78)
    key = [
        ('theme_set_theme_data', 0x17b17c, 0x90),
        ('theme_find_style', 0x17af90, 0xb0),
        ('widget_get_window_theme', 0x14f390, 0x70),
        ('assets_manager_build_asset_filename', 0xa6308, 0x90),
        ('assets_manager_set_theme', 0xa729c, 0x70),
        ('tk_init', 0x16654c, 0x80),
        ('locale_info_create', 0x107af0, 0x40),
        ('locale_info_set', 0x107ae0, 0x20),
        ('ui_loader_load_default', None, 0x60),
        ('ui_loader_load_xml', None, 0x60),
        ('ui_loader_load', None, 0x60),
    ]
    for n, a, ln in key:
        if a is None:
            fss = entry_of.get(n)
            if not fss:
                continue
            a = sorted(fss)[0]
        W(f'--- {n}  vaddr 0x{BASE+a:08x}')
        for i in im.dis(a, ln):
            lit = im.literal_of_ldr(i)
            tail = ''
            if lit and lit[2] and re.fullmatch(r'[\x20-\x7e]{4,}', lit[2] or ''):
                tail = f'   ; {lit[2][:90]!r}'
            W(f'    {i.address:08x}: {i.bytes.hex():<8} {i.mnemonic:<8} {i.op_str}{tail}')
        W('')

    # ================= 6.1 调用点实参装载 =================
    W('### 6.1 关键 API 的调用点实参装载（实测；只用于交叉验证参数个数）')
    W('规则: 打印每个 BL 前最多 12 条指令; 统计"显式写入 r0-r3"与"写入 [sp,#k] 的栈实参字"。')
    W('注意: 值可能沿用更早的寄存器而不显式重写, 故显式集合是下界; 以源码/序言为准。')
    W('')

    def arg_setup(ca, back=12):
        regs, stack = set(), set()
        insns = list(im.dis(max(0, ca - back * 4), back * 4))
        for ins in reversed(insns):
            if ins.mnemonic in ('push', 'pop', 'stmdb', 'ldmia'):
                continue
            reads, wr = ins.regs_access()
            for r in wr:
                nm = im.md.reg_name(r)
                if nm in ('r0', 'r1', 'r2', 'r3'):
                    regs.add(nm)
            for op in ins.operands:
                if op.type == ARM_OP_MEM and op.mem.base and im.md.reg_name(op.mem.base) == 'sp':
                    if ins.mnemonic.startswith('str') and op.mem.disp < 0x40:
                        stack.add(op.mem.disp)
            if ins.mnemonic in ('bx',):
                break
        return sorted(regs), sorted(stack)

    key_call_names = [
        ('theme_set_theme_data', 0x17b17c), ('theme_find_style', 0x17af90),
        ('widget_get_window_theme', 0x14f390),
        ('assets_manager_build_asset_filename', 0xa6308),
        ('assets_manager_set_theme', 0xa729c), ('tk_init', 0x16654c),
        ('locale_info_tr', 0x107b7c), ('locale_info_change', 0x107d04),
        ('locale_info_init', 0x107b20), ('locale_info_get_assets_manager', 0x107c1c),
        ('window_animator_create', 0x1b5290), ('window_animator_init', 0x1b51a0),
        ('widget_animator_init', 0x1a6fdc), ('widget_animator_create', 0x17ba34),
        ('widget_animator_manager_exec', 0x17c2a4),
    ]
    for n, tgt in key_call_names:
        sites = im.calls_to(tgt)
        if not sites:
            continue
        W(f'--- {n} @0x{BASE+tgt:08x}: {len(sites)} 个直接调用点')
        for ca in sites[:3]:
            regs, stack = arg_setup(ca)
            W(f'  BL @0x{BASE+ca:08x}  显式寄存器={regs or "-"}  栈字偏移={stack or "-"}')
            for ins in im.dis(max(0, ca - 12 * 4), 12 * 4):
                if ins.address - BASE >= ca:
                    break
                lit = im.literal_of_ldr(ins)
                tail = ''
                if lit and lit[2] and re.fullmatch(r'[\x20-\x7e]{4,}', lit[2] or ''):
                    tail = f'   ; {lit[2][:80]!r}'
                W(f'      {ins.address:08x}: {ins.bytes.hex():<8} {ins.mnemonic:<8} {ins.op_str}{tail}')
        W('')

    # ================= 7. 缺失项与相关符号 =================
    W('=' * 78)
    W('## 7. 缺失项与相关符号（实测字符串/调用证据）')
    W('=' * 78)
    W('名字\t存在?\t出现次数\t位置/命中')
    present = {s for _, s in strs}
    for r in RELATED:
        hit = name_hits(r)
        if hit and all(('\\' in s or '/' in s) and re.search(r'\.(c|h|cpp|cc)$', s) for _, s in hit):
            status = '仅源路径'
        elif hit or r in call_names:
            status = '存在'
        else:
            status = '不存在'
        W(f'{r}\t{status}\t{len(hit)}\t'
          f'{",".join("0x%06x" % o for o, _ in hit[:6]) or ("断言调用" if r in call_names else "-")}')
    W('')

    # ================= 8. 源文件路径 =================
    W('=' * 78)
    W('## 8. AWTK 源文件路径（__FILE__ 证据，可用于版本比对）')
    W('=' * 78)
    pat = re.compile(rb'[A-Za-z]:\\[^\x00\r\n]{5,220}\.(?:c|h|cpp|cc)')
    paths = sorted({m.group().decode('ascii', 'replace') for m in pat.finditer(blk)})
    for p in paths:
        if 'awtk' in p.lower():
            W(p)
    W('')

    # ================= 9. 版本含义 / 待比对 =================
    W('=' * 78)
    W('## 9. 待与 AWTK 各 tag 比对的可判定项（交给有网络侧）')
    W('=' * 78)
    W('''以下每一项都是"某版本改过就会变"的硬特征, 按可判定强度排序:

P1. theme_find_style 的返回值/参数:
    本固件 = 4 参数, 返回 style_t* (函数尾部返回 data+offset 指针, 见 §6)。
    旧版 AWTK 为 ret_t theme_find_style(theme, widget_type, name, state, style_t* style)
    (5 参数, 出参)。若某 tag 中该函数是 5 参数/ret_t -> 版本早于本次改动。
P2. tk_init 的参数:
    本固件 = 5 参数 (w, h, app_type, app_name, app_root), 第 5 参数从栈取,
    且调 system_info_init(app_type, app_name, app_root)。
    若某 tag 的 tk_init 只有 (w,h) -> 不是该版本; 需要找 tk_init 带这 5 参的 tag。
P3. assets_manager_build_asset_filename = 8 参数
    (am, path, size, theme, ratio, subpath, name, extname), 4 个栈参数。
P4. widget_get_window_theme(widget, win_theme*, default_theme*) = 3 参数。
P5. locale_info_set(locale_info_t*) 为 1 参数全局 setter; locale_info_create(name,locale)=2 参数。
P6. 默认二进制 UI 加载器不叫 ui_loader_bin, 而是 ui_loader_load_default +
    ui_loader_load (public) + ui_loader_load_widget_with_parent; XML 为 ui_loader_load_xml。
P7. 无 image_manager_set_theme / assets_manager_set_res_root / widget_set_theme /
    ui_loader_json / tk_run 这些名字; 取而代之存在全局 setter:
    theme_set(theme_t*) = 1 参数, image_manager_set(image_manager_t*) = 1 参数
    (tk_init_internal 里 theme_set(theme_default_create(NULL))、
     image_manager_set(image_manager_create()) 的断言原文可读)。
P8. 源文件路径存在性 (§8) 与 widgets/ext_widgets 目录划分。
P9. ui_loader_load_default 内含 "magic == UI_DATA_MAGIC" 断言 (vaddr 0x201c2bb8),
    即 .bin 二进制 UI 的解析入口; 旧版本若叫 ui_loader_bin 则不符。
P10. 窗口主题属性名: widget_get_window_theme (0x2014f390) 内部用
     widget_get_prop(widget, "theme_obj") 与 "default_theme_obj"
     (两串位于 0x27d334/0x27d33c, 另在 0x285d00/0x285f64 各出现一次)。
     旧版 AWTK 若用 "theme"/"default_theme" 属性名 -> 不是该版本。
''')
    W('')

    # ================= 10. 限制 =================
    W('=' * 78)
    W('## 10. 限制与不确定性')
    W('=' * 78)
    W('''1. 本库为优化构建 (+ 内联), 无断言函数的参数个数只能从序言/调用点推断, 已标 [推测];
2. 断言消息串是"源码表达式原文", 它证明的是"该版本源码里这个调用有 N 个实参",
   不等于"该函数声明有 N 个形参" (但 AWTK 内部调用几乎总是按声明传参数);
3. 未联网, 未与任何 AWTK tag 源码比对; §9 是需要网络侧完成的比对清单;
4. 存在性判定基于字符串 + 调用证据; "不存在"只说明未链接进本镜像:
   若构建使用 --gc-sections, 未被引用的函数会被丢弃, 不能据此断言源码中没有该函数;
   本报告中"不存在"的强证据仅限 ui_loader_bin (职责由 ui_loader_load_default 承担),
   其余按 [推测] 处理;
5. 本方向可判定的参数个数已全部给出; 无法确定形参个数的函数已在 §5 标 "-"。
''')

    logs = os.path.join(ROOT, 'docs/analysis/logs')
    os.makedirs(logs, exist_ok=True)
    out = os.path.join(logs, 'T11-apis.txt')
    open(out, 'w').write('\n'.join(L) + '\n')
    print(f'wrote {out} ({len(L)} lines)')


if __name__ == '__main__':
    main()
