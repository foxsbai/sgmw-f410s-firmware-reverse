#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
T11 formats —— AWTK 资源/序列化格式特征（版本指纹）

分析对象（只读，不改动）:
  1) ROMA UI .bin (raw/ui/*.bin) 魔数与头部布局
  2) raw/styles/default.bin 头部与记录结构、字段宽度
  3) assets/__assets_default.inc 模板结构（#ifdef / 函数 / 宏）
  4) UI .bin 内出现的控件类名

用法:
  python3 -I scripts/t11_formats.py > docs/analysis/logs/T11-formats.txt
"""

import hashlib
import pathlib
import re
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERS = ["v1_06", "v1_09", "v3_0_14"]
UI_MAGIC = 0x11221212
STYLE_MAGIC = 0xFAFBFCFD
TYPE_SLOT = 32


def hx(d, n=64):
    return d[:n].hex(" ")


def slot_str(d, off, n=TYPE_SLOT):
    return d[off:off + n].split(b"\x00")[0].decode("utf-8", "replace")


# ---------------------------------------------------------------- UI .bin
def parse_ui_widgets(data, pos, depth=0, top=False):
    """解析一个控件表（子表），返回 (pos, nodes)。空字节=表结束。

    top=True 时允许在文件尾直接结束：实测顶层只有 1 个根控件，
    且文件末尾没有额外的顶层 0x00（根控件自身子表的终止字节即文件最后
    一个 0x00，解析后 pos == len）。
    """
    nodes = []
    while True:
        if pos >= len(data):
            if top:
                return pos, nodes
            raise ValueError(f"子表未以 0x00 结束就到达文件尾 (depth={depth})")
        if data[pos] == 0:
            return pos + 1, nodes
        if data[pos:pos + TYPE_SLOT].count(0) == 0:
            raise ValueError(f"类型槽无 NUL 终止 @{pos:#x}")
        if pos + TYPE_SLOT + 16 > len(data):
            raise ValueError(f"类型槽+几何越界 @{pos:#x}")
        t = slot_str(data, pos)
        x, y, w, h = struct.unpack("<iiii", data[pos + 32:pos + 48])
        if not re.fullmatch(r"[a-z][a-z0-9_]*", t):
            raise ValueError(f"类型名异常 {t!r} @{pos:#x}")
        pos += 48
        props = []
        while True:
            j = data.find(b"\x00", pos)
            if j < 0:
                raise ValueError("属性键未终止")
            k = data[pos:j].decode("utf-8", "replace")
            pos = j + 1
            if k == "":
                break
            j = data.find(b"\x00", pos)
            if j < 0:
                raise ValueError("属性值未终止")
            v = data[pos:j].decode("utf-8", "replace")
            pos = j + 1
            props.append((k, v))
        pos, kids = parse_ui_widgets(data, pos, depth + 1)
        nodes.append({"type": t, "geo": (x, y, w, h), "props": props, "children": kids})


def walk(nodes):
    for n in nodes:
        yield n
        yield from walk(n["children"])


def analyze_ui(path):
    d = path.read_bytes()
    out = []
    magic = struct.unpack("<I", d[:4])[0]
    out.append(f"文件      : {path.relative_to(ROOT)}")
    out.append(f"大小      : {len(d)} B")
    out.append(f"头 64B    : {hx(d)}")
    out.append(f"magic     : 0x{magic:08X} ({'== 0x11221212' if magic == UI_MAGIC else '!!! 不符'})")
    out.append(f"magic 后  : 直接是控件类型槽（无额外头字段）: {slot_str(d, 4)!r}")
    pos, nodes = parse_ui_widgets(d, 4, top=True)
    allnodes = list(walk(nodes))
    out.append(f"解析消耗  : {pos} / {len(d)} "
               f"({'恰好到文件尾（结构自洽）' if pos == len(d) else '!!! 残留 %d B' % (len(d)-pos)})")
    out.append(f"根控件    : {len(nodes)} 个 -> {[n['type'] for n in nodes]}")
    out.append(f"控件总数  : {len(allnodes)}（含根）")
    types = {}
    for n in allnodes:
        types[n["type"]] = types.get(n["type"], 0) + 1
    out.append("控件类名计数: " + ", ".join(f"{k}×{v}" for k, v in sorted(types.items())))
    geo = [n["geo"] for n in allnodes]
    out.append(f"几何字段   : 首控件 x,y,w,h={geo[0]}；全树均为 4×s32 LE，无其他头字段")
    props = {}
    for n in allnodes:
        for k, v in n["props"]:
            props.setdefault(k, 0)
            props[k] += 1
    out.append(f"属性键集合（{len(props)} 种）: " + ", ".join(f"{k}×{v}" for k, v in sorted(props.items())))
    # style:xxx:yyy 前缀抽样
    sty = sorted({k for k in props if k.startswith("style:")})
    out.append(f"内联样式键（{len(sty)} 种）: " + ", ".join(sty[:40]))
    # 空属性值 / 特殊记号
    empties = sum(1 for n in allnodes for k, v in n["props"] if v == "")
    out.append(f"空属性值条数: {empties}")
    sel = {}
    for n in allnodes:
        for k, v in n["props"]:
            if k in ("draw_type", "format", "self_layout", "feedback",
                     "with_focus_state", "auto_adjust_size", "text_align_h",
                     "text_align_v", "vertical", "show_text", "visible"):
                sel.setdefault(k, set()).add(v)
    out.append("关键属性取值: " + "; ".join(
        f"{k}={sorted(v)}" for k, v in sorted(sel.items())))
    out.append("")
    return "\n".join(out), allnodes


# ---------------------------------------------------------------- style bin
def analyze_style(path):
    d = path.read_bytes()
    out = []
    magic, f1, count, data_off = struct.unpack("<IIII", d[:16])
    out.append(f"文件      : {path.relative_to(ROOT)}")
    out.append(f"大小      : {len(d)} B  md5={hashlib.md5(d).hexdigest()}")
    out.append(f"头 16B    : {hx(d, 16)}")
    out.append(f"magic     : 0x{magic:08X} ({'== 0xFAFBFCFD' if magic == STYLE_MAGIC else '!!! 不符'})")
    out.append(f"+0x04     : {f1} (0x{f1:08X})")
    out.append(f"+0x08     : record_count = {count}")
    out.append(f"+0x0C     : data_offset  = 0x{data_off:X} ({data_off})")
    out.append(f"+0x10 槽  : 默认 state = {slot_str(d, 0x10)!r}")
    out.append(f"+0x30 槽  : 默认 style = {slot_str(d, 0x30)!r}")

    # 条目区：32B type + u32 off + 32B state + 32B style = 100B
    entries = []
    pos = 0x50
    while pos + 100 <= data_off:
        t = slot_str(d, pos)
        off = struct.unpack("<I", d[pos + 32:pos + 36])[0]
        st = slot_str(d, pos + 36)
        sty = slot_str(d, pos + 68)
        if not t:
            break
        entries.append((t, off, st, sty))
        pos += 100
    out.append(f"条目区    : 0x50 → 0x{pos:X}，{len(entries)} 条，每条 {100} B "
               f"(type 32 + off u32 + state 32 + style 32)")
    out.append(f"条目后残留: {data_off - pos} B，首字符串 = {slot_str(d, pos)!r}（无 offset 字段）")
    out.append(f"条目偏移  : 全部 4 字节对齐 = {all(e[1] % 4 == 0 for e in entries)}；"
               f"最小 0x{min(e[1] for e in entries):X} 最大 0x{max(e[1] for e in entries):X}")

    # 数据区记录
    recs = []
    pos = data_off
    types_seen = {}
    klen_seen = {}
    vlen_seen = {}
    prop_keys = {}
    while pos < len(d):
        base = pos
        cnt = struct.unpack("<I", d[pos:pos + 4])[0]
        pos += 4
        props = []
        for _ in range(cnt):
            typ, klen = d[pos], d[pos + 1]
            vlen = struct.unpack("<H", d[pos + 2:pos + 4])[0]
            pos += 4
            key = d[pos:pos + klen].rstrip(b"\x00").decode("utf-8", "replace")
            pos += klen
            val = d[pos:pos + vlen]
            pos += vlen
            props.append((typ, key, val))
            types_seen[typ] = types_seen.get(typ, 0) + 1
            klen_seen[klen] = klen_seen.get(klen, 0) + 1
            vlen_seen[vlen] = vlen_seen.get(vlen, 0) + 1
            prop_keys[key] = prop_keys.get(key, 0) + 1
        recs.append((base, props))
    out.append(f"数据区    : 0x{data_off:X} → 0x{pos:X}；解析出 {len(recs)} 条记录 "
               f"({'恰好到文件尾' if pos == len(d) else '!!! 残留'})")
    out.append(f"记录头    : u32 prop_count（4B）")
    out.append(f"属性条目  : u8 type + u8 key_len(含NUL) + u16 value_len + key + value")
    out.append(f"type 值分布 : " + ", ".join(f"0x{k:02X}×{v}" for k, v in sorted(types_seen.items())))
    out.append(f"key_len 分布: " + ", ".join(f"{k}×{v}" for k, v in sorted(klen_seen.items())))
    out.append(f"value_len 分布: " + ", ".join(f"{k}×{v}" for k, v in sorted(vlen_seen.items())))
    out.append(f"属性键数  : {len(prop_keys)} 种；样例: " + ", ".join(sorted(prop_keys)[:30]))
    pcounts = [len(p) for _, p in recs]
    out.append(f"每条记录属性数: min={min(pcounts)} max={max(pcounts)} 平均={sum(pcounts)/len(pcounts):.1f}")
    used = {e[1] for e in entries}
    out.append(f"条目未引用记录: {[hex(o) for o, _ in recs if o not in used]}")
    # 完整条目前若干条
    for i, (t, off, st, sty) in enumerate(entries[:8], 1):
        keys = [k for _, k, _ in dict(recs).get(off, [])]
        out.append(f"  [{i:03d}] type={t} state={st} style={sty} off=0x{off:X} props={keys}")

    # 控件类型/状态/样式名全集（版本指纹）
    tcount = {}
    for e in entries:
        tcount[e[0]] = tcount.get(e[0], 0) + 1
    out.append(f"控件类型全集（{len(tcount)} 种）: " + ", ".join(f"{k}×{v}" for k, v in sorted(tcount.items())))
    out.append(f"状态全集（{len({e[2] for e in entries})} 种）: " + ", ".join(sorted({e[2] for e in entries})))
    out.append(f"样式名全集（{len({e[3] for e in entries})} 种）: " + ", ".join(sorted({e[3] for e in entries})))

    # 属性键 -> (type, value_len) 交叉表：type 字节语义指纹
    kt = {}
    for _, props in recs:
        for typ, k, v in props:
            kt.setdefault(k, {}).setdefault((typ, len(v)), 0)
            kt[k][(typ, len(v))] += 1
    out.append("属性键 -> (type,value_len) 交叉表:")
    for k in sorted(kt):
        combos = ", ".join(f"type=0x{t:02X}/len={l}×{n}" for (t, l), n in sorted(kt[k].items()))
        out.append(f"  {k:22s} {combos}")
    out.append("")
    return "\n".join(out), (magic, f1, count, data_off, len(entries), types_seen, klen_seen, vlen_seen)


# ---------------------------------------------------------------- inc 模板
def analyze_inc(path):
    raw = path.read_bytes()
    txt = raw.decode("utf-8", errors="replace").replace("\r\n", "\n")
    lines = txt.splitlines()
    out = []
    out.append(f"文件      : {path.relative_to(ROOT)}")
    out.append(f"原始大小  : {len(raw)} B  md5={hashlib.md5(raw).hexdigest()}")
    crlf = raw.count(b"\r\n")
    lf = raw.count(b"\n")
    bom = raw[:3] == b"\xef\xbb\xbf"
    out.append(f"行尾      : CRLF×{crlf} / LF×{lf}  BOM={bom}  行数={len(lines)}")
    out.append(f"换行归一后: {len(txt)} B")
    directives = [ln.strip() for ln in lines if ln.strip().startswith("#")]
    funcs = sorted(set(re.findall(r"\b([a-z_][a-z0-9_]*)\s*\(", txt)))
    macros = sorted(set(re.findall(r"#(?:ifdef|ifndef|if|elif)\s+([A-Za-z_][A-Za-z0-9_]*)", txt)))
    out.append("预处理行:")
    for ln in directives:
        out.append("  " + ln)
    out.append("宏名      : " + ", ".join(macros))
    out.append("函数/调用 : " + ", ".join(funcs))
    out.append("全文:")
    for i, ln in enumerate(lines, 1):
        out.append(f"  {i:02d}| {ln}")
    out.append("")
    return "\n".join(out), (tuple(directives), tuple(macros), tuple(funcs))


def main():
    out = []
    out.append("=" * 78)
    out.append("T11 资源/序列化格式特征（AWTK 版本指纹）")
    out.append("=" * 78)
    out.append("")

    # ---- 1) UI .bin
    out.append("## 1. UI .bin 魔数与头部布局")
    out.append("")
    all_types = {}
    for v in VERS:
        base = ROOT / "extracted/instrument" / v / "roma/assets/default/raw/ui"
        files = sorted(base.glob("*.bin"))
        out.append(f"[{v}] ui/*.bin 共 {len(files)} 个")
        for f in files:
            txt, nodes = analyze_ui(f)
            out.append(txt)
            for n in walk(nodes):
                all_types[n["type"]] = all_types.get(n["type"], 0) + 1
    out.append(f"全部 UI .bin 出现过的控件类名（合并）: {sorted(all_types)}")
    out.append("")
    out.append("UI .bin 跨版本 md5:")
    for v in VERS:
        base = ROOT / "extracted/instrument" / v / "roma/assets/default/raw/ui"
        for f in sorted(base.glob("*.bin")):
            out.append(f"  {v:8s} {hashlib.md5(f.read_bytes()).hexdigest()}  {f.name}")
    out.append("")

    # ---- 2) styles/default.bin
    out.append("## 2. styles/default.bin 头部与记录结构")
    out.append("")
    style_summaries = {}
    for v in VERS:
        f = ROOT / "extracted/instrument" / v / "roma/assets/default/raw/styles/default.bin"
        txt, summ = analyze_style(f)
        out.append(f"[{v}]")
        out.append(txt)
        style_summaries[v] = summ
    out.append("跨版本一致性: " + ("三者字节完全相同" if len({hashlib.md5((ROOT / 'extracted/instrument' / v / 'roma/assets/default/raw/styles/default.bin').read_bytes()).hexdigest() for v in VERS}) == 1 else "存在差异"))
    out.append("")

    # ---- 3) inc 模板
    out.append("## 3. __assets_default.inc 模板结构")
    out.append("")
    inc_summ = {}
    for v in VERS:
        f = ROOT / "extracted/instrument" / v / "roma/assets/__assets_default.inc"
        txt, summ = analyze_inc(f)
        out.append(f"[{v}]")
        out.append(txt)
        inc_summ[v] = summ
    out.append("跨版本一致性: " + ("三者字节完全相同" if len({hashlib.md5((ROOT / 'extracted/instrument' / v / 'roma/assets/__assets_default.inc').read_bytes()).hexdigest() for v in VERS}) == 1 else "存在差异"))
    out.append("")

    # ---- 4) 控件类名汇总
    out.append("## 4. UI .bin 内控件类型名字符串")
    out.append("")
    out.append("说明: type 槽是 32 字节 NUL 填充的裸 ASCII 字符串，位于每个控件记录开头；")
    out.append("      .bin 内没有单独的类名字符串表，类的注册名即 type 槽内容。")
    out.append("实测出现的类名: " + ", ".join(f"{k}({v})" for k, v in sorted(all_types.items())))
    out.append("")

    # ---- 5) 固件内 AWTK 源码路径（格式/版本指纹）
    out.append("## 5. 固件内 AWTK 源码路径（版本指纹）")
    out.append("")
    fw = ROOT / "extracted/instrument/v1_09/update.bin"
    d = fw.read_bytes()
    strs = re.findall(rb"[\x20-\x7e]{6,}", d)
    awtk_files = set()
    for s in strs:
        t = s.decode("latin-1")
        if "lib\\awtk\\awtk\\" in t or "lib/awtk/awtk/" in t:
            awtk_files.add(t.replace("/", "\\").split("\\")[-1])
    out.append(f"update.bin 中出现的 AWTK 源文件名（{len(awtk_files)} 个）:")
    for x in sorted(awtk_files):
        out.append("  " + x)
    out.append("")
    out.append("关键格式相关文件存在性（字符串计数）:")
    for tok in ["ui_loader_xml.c", "ui_loader_bin", "ui_loader_default.c",
                "style_factory_bin", "style_const", "asset_loader_default.c",
                "fscript.c", "canvas_offline.inc", "svg_path.c", "bsvg_draw.c",
                "image_g2d.c", "file_browser.c", "candidates.c", "mledit.c",
                "theme_default.c", "theme.c", "tk_init_assets"]:
        out.append(f"  {tok:26s} {d.count(tok.encode())}")
    out.append("")
    out.append("说明: 上述路径来自 __FILE__ 字符串，只能证明文件被编译/其断言被引用；")
    out.append("      未出现不等于未编译（无空白断言的 TU 不会留下文件名）。")
    out.append("")
    out.append("固件内的二进制 UI 加载器（实测）:")
    for pat in [b"magic == UI_DATA_MAGIC", b"rbuffer_read_binary(&rbuffer, &desc",
                b"rbuffer_read_string(&rbuffer, &key)", b"rbuffer_read_string(&rbuffer, &value)",
                b"rbuffer_peek_uint8(&rbuffer, &widget_end_mark)",
                b"rbuffer_read_uint32(&rbuffer, &magic)"]:
        i = d.find(pat)
        if i >= 0:
            out.append(f"  file 0x{i:X} (main-block r=0x{i-0x40000:X}) "
                       f"vaddr 0x{0x20000000+i-0x40000:X}: {pat.decode()}")
    out.append("  -> 证明存在按 rbuffer 读 type[32]+rect+key/value+单字节 widget_end_mark 的加载器")
    out.append("  -> 但固件里找不到 ui_loader_bin.c / ui_loader_default.c 的 __FILE__ 路径")
    out.append("     （字符串计数均为 0），无法仅凭字符串判定该 TU 的源文件名。")
    out.append("")

    # ---- 6) 结论
    out.append("## 6. 结论（格式特征 → 版本指向）")
    out.append("")
    out.append("实测:")
    out.append("  * UI .bin：v1_09 只有 2 个 ui/*.bin，故扩样到 v1_06/v3_0_14 共 10 个，")
    out.append("    10/10 magic=0x11221212；magic 后无版本/长度字段，直接是控件记录；")
    out.append("    type[32]+4×s32(几何)+属性键值对+单字节 0x00 子表终止，顶层到文件尾。")
    out.append("    v1_06 与 v3_0_14 的 4 个 ui/*.bin md5 完全相同；v1_09 是另一代 UI")
    out.append("    （改名 *_window、home 由 304 控件增至 386）。")
    out.append("  * UI 控件类型只有 7 种：window/view/image/image_animation/label/pages/progress_bar；")
    out.append("    但属性键集合（style:normal:*、self_layout、draw_type、format、feedback、")
    out.append("    with_focus_state、auto_adjust_size、show_text、vertical、max）是生成器格式指纹。")
    out.append("  * styles/default.bin：三版字节相同 md5=a1f8ec57d78b6ae0fcaddb4be10a46ac；")
    out.append("    16B 头 {magic 0xFAFBFCFD, 0, 188, 0x497C}，32B 槽，条目 100B，")
    out.append("    记录 = u32 prop_count + {u8 type, u8 key_len, u16 value_len, key, value}；")
    out.append("    type 实测三种 0x06(75)/0x07(484)/0x0E(70)，旧注释“恒为 0x07”有误。")
    out.append("  * default.bin 条目覆盖 50 个控件类，含 rich_text/svg/overlay/hscroll_label/")
    out.append("    slide_menu/slide_view/slide_indicator_arc/text_selector/line_number/mledit/")
    out.append("    candidates/system_bar_bottom/combo_box_ex/dragger/calibration_win/")
    out.append("    color_component/progress_circle/gif；19 个状态名、13 个样式名；")
    out.append("    187 条 entry + 1 条未被引用的全局默认记录(@0x497C, normal/default,")
    out.append("    色值 #F4F4F4/#444444) + 尾部 32B 'window' 类型槽。")
    out.append("  * __assets_default.inc：649B/CRLF/29 行，宏仅 WITH_FS_RES/WITH_STB_IMAGE/")
    out.append("    WITH_VGCANVAS/WITH_TRUETYPE_FONT；函数 assets_init_default/")
    out.append("    assets_manager/assets_manager_preload/tk_init_assets；图片/字体分支为空")
    out.append("    → FS 资源模式，只预载 STYLE。三版字节相同。")
    out.append("  * 固件确实含二进制 UI 加载器（UI_DATA_MAGIC + rbuffer_read_binary(&desc)/")
    out.append("    read_string(key/value)/peek_uint8(widget_end_mark)），与上面的解析格式吻合。")
    out.append("  * 固件 AWTK 源文件名 43 个，含 asset_loader_default.c、fscript.c、svg_path.c、")
    out.append("    bsvg_draw.c、image_g2d.c、canvas_offline.inc、file_browser.c、candidates.c、")
    out.append("    mledit.c、children_layouter_list_view.c、self_layouter_menu.c、")
    out.append("    vgcanvas_nanovg_vg.c、gpinyin/libunibreak、mem_allocator_*.h。")
    out.append("")
    out.append("推测 [推测]:")
    out.append("  * type 字节语义对应 AWTK value_type_t：0x06=INT32、0x07=UINT32(color)、")
    out.append("    0x0E=WSTRING（AWTK 的 wstr 内部为 UTF-8，故表现为 NUL 结尾 ASCII）。")
    out.append("  * 上述特征整体落在 AWTK 1.7–2.0 段：asset_loader 抽象、fscript、svg/bsvg、")
    out.append("    mutable_image、rich_text、file_browser、candidates、line_number 均已存在。")
    out.append("    若 rich_text 确为 1.8 引入，则版本指向 1.8.x；格式本身无法排除 2.0。")
    out.append("  * 三个仪表版本共用同一 AWTK 构建（default.bin 与 inc 三版字节相同），")
    out.append("    版本只需定一次。")
    out.append("")
    out.append("待比对清单（交监督者按 tag 核对）:")
    out.append("  1) src/ui_loader/ui_loader_bin.c 是否存在：UI_DATA_MAGIC 是否为 0x11221212，")
    out.append("     desc 是否 48B(type[32]+4×int32)，子表终止是否为单字节 0x00。")
    out.append("  2) 用各 tag 的 design/default/raw/styles/default.xml 生成 default.bin：")
    out.append("     是否为 188 记录/187 entry/100B entry/50 类型/type 值 0x06,0x07,0x0E。")
    out.append("  3) assets 生成器模板是否包含 tk_init_assets() 与上述四个宏、")
    out.append("     assets_manager_preload(am, ASSET_TYPE_STYLE, \"default\")。")
    out.append("  4) 是否存在 src/tkc/fscript.c、src/base/asset_loader_default.c、src/svg/、")
    out.append("     3rd/xm/src/vgcanvas_nanovg_vg.c、src/base/canvas_offline.inc。")
    out.append("  5) 往返测试：候选 tag 编译 bin2xml/xml_to_bin，对 home_window.bin 做")
    out.append("     bin→xml→bin 字节比较 + 属性键集合比较；default.bin 与 style_gen 输出比对。")
    out.append("")

    text = "\n".join(out)
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
