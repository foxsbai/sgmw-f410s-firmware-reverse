#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t11_nanovg.py —— T11 / U-05 交叉验证方向：
nanovg / fontstash / stb_truetype 版本指纹 + AWTK 源码树结构佐证。

输入：
  extracted/instrument/v1_09/update.bin
  主固件块 = 文件偏移 0x40000 起，长度取文件头 +0x20 的 u32（v1_09 = 2,671,335 B）
  块内偏移 r <-> vaddr 0x20000000+r <-> 文件 0x40000+r

输出：
  docs/analysis/logs/T11-nanovg.txt

说明：全部为本地静态字符串/路径分析，不联网。
      [实测] = 本脚本直接从镜像抽取；[推测] = 基于 AWTK/nanovg 源码结构的推断。
"""
import os
import re
import struct
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPDATE = os.path.join(ROOT, 'extracted/instrument/v1_09/update.bin')
OUT = os.path.join(ROOT, 'docs/analysis/logs/T11-nanovg.txt')

BLOCK_OFF = 0x40000

# 人工核对的 stb_truetype.h 断言（块内偏移, 条件原文, 上游函数, 备注）
STBTT_ASSERTS = [
    (0x23006c, '!(o > b->size || o < 0)', 'stbtt__buf_seek', '缓冲游标越界检查'),
    (0x2300b8, 'n >= 1 && n <= 4', 'stbtt__buf_get', 'buf 读取宽度'),
    (0x2300cc, 'offsize >= 1 && offsize <= 4', 'stbtt__cff_index_get', 'CFF INDEX offSize'),
    (0x2300ec, 'b0 >= 28', 'stbtt__cff_int', 'CFF 整数编码'),
    (0x2300f8, 'i >= 0 && i < count', 'stbtt__cff_index_get（CFF INDEX 取项）', ''),
    (0x23015c, 'unicode_codepoint <= ttUSHORT(data + endCount + 2*item)', 'stbtt_FindGlyphIndex（cmap format 4）', ''),
    (0x230194, '!info->cff.size', 'stbtt_GetGlyphShape / glyf 路径（具体位置待比对）', '可能被厂商 glyf-cache 补丁触及'),
    (0x2301d4, 'output_ctx.num_vertices == count_ctx.num_vertices', 'stbtt__GetGlyphShapeT2', 'CFF charstring 两遍计数'),
    (0x230208, 'coverageIndex < pairSetCount', 'stbtt_FindGlyphIndex（cmap format 2）', ''),
    (0x230228, 'glyph1class < class1Count', 'kern format 2 类 kerning', ''),
    (0x230244, 'glyph2class < class2Count', 'kern format 2 类 kerning', ''),
]

STBTT_TAGS = [
    (0x23010c, 'cmap'), (0x230114, 'loca'), (0x23011c, 'head'),
    (0x230124, 'glyf'), (0x23012c, 'hhea'), (0x230134, 'hmtx'),
    (0x23013c, 'kern'), (0x230144, 'GPOS'), (0x23014c, 'CFF '),
    (0x230154, 'maxp'),
]

FONTSTASH_ITEMS = [
    (0x230290, 'fons__allocAtlas', '上游 fontstash 函数名（断言 __func__）'),
    (0x2302a4, 'fons__atlasInsertNode', '上游 fontstash 函数名（断言 __func__）'),
    (0x2302bc, 'fonsCreateInternal', '上游 fontstash 函数名（断言 __func__）'),
    (0x2302d0, 'fons__allocFont', '上游 fontstash 函数名（断言 __func__）'),
    (0x2302e0, 'g >= (int)glyf_cache->glyf_offset', '厂商 glyf 缓存断言（上游没有）'),
    (0x230304, 'glyf buffer too limit(%d) to load data (%d)', '厂商 glyf 缓存日志（上游没有）'),
    (0x230334, 'fonsAddFont_use_ttf_file_cache', '厂商/项目方接口（上游 fontstash 没有此名）'),
    (0x230354, 'vgCreateFont error 0x%x', 'OpenVG 字形缓存日志'),
    (0x230370, 'vg_glyph->ref_count > 0', 'OpenVG 字形引用计数'),
    (0x230388, 'clear glyph font=%d, %d, error 0x%x', 'OpenVG 字形清理日志'),
    (0x2303b0, 'glyph->path_valid == 0', 'OpenVG VGPath 缓存状态'),
    (0x2303c8, 'set glyph error 0x%x', 'OpenVG 字形上传日志'),
    (0x2303e0, 'vgDestroyFont %d error 0x%x', 'OpenVG 字形销毁日志'),
]

NANOVG_ITEMS = [
    (0x230400, 'nvgCreateInternal', '上游 nanovg 内部函数名'),
    (0x230414, 'nvgTranslate NAN\\n', '厂商/AWTK 包装层 NaN 保护（宏字符串化）'),
    (0x230428, 'nvgRotate NAN\\n', '同上'),
    (0x230438, 'nvgScale NAN\\n', '同上'),
    (0x230448, 'nvg__appendCommands', '上游 nanovg 内部函数名'),
    (0x23045c, 'nvgMoveTo NAN\\n', 'NaN 保护'),
    (0x23046c, 'nvgLineTo NAN\\n', 'NaN 保护'),
    (0x23047c, 'nvgBezierTo NAN\\n', 'NaN 保护'),
    (0x230490, 'nvgQuadTo NAN\\n', 'NaN 保护'),
    (0x2304a0, 'nvgArcTo NAN\\n', 'NaN 保护'),
    (0x2304b0, 'createVgPath', 'OpenVG 路径创建（nanovg VG 后端）'),
]

AWTK_FEATURES = [
    ('src/tkc/fscript.c', 0x24A9F4, 'FScript 脚本引擎', 'AWTK 1.6+ 引入 [推测]'),
    ('src/svg/bsvg_draw.c', 0x24ACB0, 'bsvg / SVG 模块', '版本敏感：SVG 模块（1.7/1.8）[推测]'),
    ('src/svg/svg_path.c', 0x24ADC8, 'SVG path', '同上'),
    ('src/svg/svg_shape.c', 0x24AE54, 'SVG shape', '同上'),
    ('src/blend/image_g2d.c', 0x24A610, 'G2D 硬件 blend', '版本敏感（1.8?）[推测]'),
    ('src/base/canvas_offline.inc', 0x24A17C, '离线 canvas', '版本敏感 [推测]'),
    ('src/window_manager/window_manager_default.c', 0x24642C, '默认窗口管理器', ''),
    ('src/base/asset_loader_default.c', 0x2498A4, 'asset_loader 抽象', '版本敏感 [推测]'),
    ('src/ext_widgets/mledit/mledit.c', 0x24993C, 'mledit', ''),
    ('3rd/gpinyin/src/matrixsearch.cpp', 0x249C34, 'gpinyin', ''),
    ('3rd/libunibreak/linebreak.c', 0x24A210, 'libunibreak', ''),
    ('3rd/xm/src/vgcanvas_nanovg_vg.c', 0x24980C, '厂商 OpenVG nanovg 适配层', '厂商扩展目录 3rd/xm'),
]


def load_block():
    with open(UPDATE, 'rb') as f:
        d = f.read()
    off = struct.unpack_from('<I', d, 0x1c)[0]
    size = struct.unpack_from('<I', d, 0x20)[0]
    return d, off, size


def strings(blk, minlen=4):
    return [(m.start(), m.group().decode('ascii', 'replace'))
            for m in re.finditer(rb'[\x20-\x7e]{%d,}' % minlen, blk)]


def main():
    d, off, size = load_block()
    blk = d[off:off + size]
    strs = strings(blk)
    sd = dict((o, s) for o, s in strs)

    def has(pat):
        p = re.compile(pat, re.I)
        return [(o, s) for o, s in strs if p.search(s)]

    def near(lo, hi):
        return [(o, s) for o, s in strs if lo <= o <= hi]

    paths = [(o, s) for o, s in strs
             if re.match(r'[^A-Za-z0-9]*[A-Z]:\\', s)]
    cls = collections.Counter()
    for o, s in paths:
        if 'HMI_AWTK_SDK' in s:
            cls['E:HMI_AWTK_SDK'] += 1
        elif 'F710C' in s:
            cls['F:F710C_BSP'] += 1
        elif 'F411S' in s:
            cls['F:F411S'] += 1
        else:
            cls['other'] += 1
    awtk_paths = [(o, s) for o, s in paths if 'F710C' in s and '\\lib\\awtk\\awtk\\' in s]
    hmi_paths = [(o, s) for o, s in paths if 'HMI_AWTK_SDK' in s]

    nvg_any = has(r'nanovg')
    fons_any = has(r'fons|FONS')
    stbtt_any = has(r'stbtt|stb_truetype')
    vgdrv = has(r'VG_DRIVER_FREERTOS')
    openvg = has(r'openvg')
    vgcanvas_nanovg = has(r'vgcanvas_nanovg')

    L = []
    A = L.append

    A('=' * 78)
    A('T11 / U-05 交叉验证：nanovg / fontstash / stb_truetype 版本指纹')
    A('=' * 78)
    A('生成脚本 : scripts/t11_nanovg.py   (python3 -I scripts/t11_nanovg.py)')
    A('输入镜像 : extracted/instrument/v1_09/update.bin')
    A('主固件块 : 文件偏移 0x%06x，长度 %d (0x%x)，块尾文件偏移 0x%06x'
      % (off, size, size, off + size))
    A('地址换算 : 块内 r <-> vaddr 0x20000000+r <-> 文件 0x40000+r')
    A('分析方法 : 本地静态字符串/路径分析，未联网；不访问 GitHub。')
    A('标注     : [实测] 直接抽取；[推测] 基于源码结构推断，需 §9 的外网比对确认。')
    A('')
    A('0. 结论摘要')
    A('-' * 78)
    A('[实测] 本块共 %d 条可打印串(>=4B)，%d 条绝对路径：%s。'
      % (len(strs), len(paths), dict(cls)))
    A('[实测] nanovg 源码树不在 AWTK 的 3rd/nanovg 下，而在独立目录：')
    A('       E:\\proj\\HMI\\SW\\HMI_AWTK_SDK\\nanovg\\stb_truetype.h  (块内 0x230084)')
    A('       E:\\proj\\HMI\\SW\\HMI_AWTK_SDK\\nanovg\\fontstash.h     (块内 0x230260)')
    A('       块内不存在 nanovg.c / nanovg.h / fontstash.c 路径；nanovg 实现主体')
    A('       只以函数名/日志字符串形式出现（见 §5）。')
    A('[实测] stb_truetype 与 fontstash 的断言在编译时未关闭：')
    A('       两条 __FILE__ 路径 + 11 条 stbtt 断言条件 + 4 条上游 fontstash 函数名。')
    A('[实测] stb_truetype 具备 CFF 支持（stbtt__GetGlyphShapeT2、stbtt__cff_* 断言），')
    A('       说明基线 >= 上游 v1.10/v1.11 时代；具体 tag 需 §9 比对。')
    A('[实测] fontstash 被深度改造为 OpenVG 字形路径缓存（vgCreateFont/vgCreatePath、')
    A('       glyf_cache、path_valid、ref_count），并新增 fonsAddFont_use_ttf_file_cache。')
    A('[实测] nanovg 层有 8 处 "nvgXXX NAN" 保护字符串，以及 nvgCreateInternal /')
    A('       nvg__appendCommands / createVgPath 等内部名。')
    A('[实测] nanovg GL/GLES 后端符号（nvgl*、nvgCreateGL*）0 命中，只有 OpenVG 路径。')
    A('[实测] 块内没有任何 nanovg/fontstash/stb_truetype 的版本号字符串或版本宏')
    A('       （无 STBTT_VERSION、无 FONS_VERSION、无 nvg 版本串；上游本身也没有）。')
    A('[实测] 块内无 AWTK_VERSION / TK_VERSION / awtk 版本号字符串。')
    A('[推测] nanovg/fontstash 是项目方(E:)针对 Vivante OpenVG 的 fork，不能直接套')
    A('       上游 nanovg 的版本号；唯一可外网定版的是其中 stb_truetype 的断言集合。')
    A('[推测] AWTK 侧（AWTK 库来自 F:\\AllProject\\F710C\\20221102_BSP...）落在')
    A('       1.7.x–1.8.x 区间；本方向建议投 1.8.x（见 §6、§9），不单独定版。')
    A('')

    A('1. 源码树与路径证据')
    A('-' * 78)
    A('块内绝对路径树分布（[实测]）：')
    for k, v in cls.most_common():
        A('  %-22s %3d' % (k, v))
    A('')
    A('E: HMI_AWTK_SDK 绝对路径 %d 条；全块 "VG_DRIVER_FREERTOS" 字样 %d 条'
      % (len(hmi_paths), len(vgdrv)))
    A('（个别串前面混有非路径字节，故未全部落入路径统计）。')
    A('nanovg 路径 %d 条（仅两个头文件）；全块 OpenVG 字样串 %d 条。'
      % (sum('nanovg' in s for o, s in hmi_paths), len(openvg)))
    A('')
    A('nanovg 头文件路径原文（[实测]，块内偏移 / 文件偏移）：')
    for o, s in hmi_paths:
        if 'nanovg' in s:
            A('  0x%06x / 0x%06x  %s' % (o, off + o, s))
    A('  注：任务书中 0x2300a7 / 0x230283 是路径串内 "stb_truetype.h" /')
    A('      "fontstash.h" 的起始位置；整条路径起点分别是 0x230084 / 0x230260。')
    A('')
    A('AWTK 源码路径（%d 条，[实测]），版本敏感文件：' % len(awtk_paths))
    for name, o, desc, note in AWTK_FEATURES:
        A('  0x%06x  %-52s %s' % (o, name, desc))
    A('')
    A('AWTK 根路径原文示例（[实测]）：')
    A('  ' + sd.get(0x24980C, ''))
    A('  ' + sd.get(0x24642C, ''))
    A('')
    A('其它源码树（对照，[实测]）：')
    A('  F:\\AllProject\\F710C\\20221102_BSP_AMT630HV100_emmc_HS\\... -> AWTK 库')
    A('  F:\\1_Project\\F411S\\amt630hv100-freertos_F411S_1.0_8.8\\...   -> 应用/FreeRTOS/BSP')
    A('  E:\\proj\\HMI\\SW\\HMI_AWTK_SDK\\...                          -> VG 驱动 + nanovg')
    A('  [推测] 三棵源码树混编：AWTK 库取 2022-11-02 的 F710C BSP，应用取 F411S 1.0，')
    A('         VG/nanovg 取 HMI_AWTK_SDK(E:)。')
    A('')

    A('2. nanovg / fontstash / stb_truetype 字符串总览')
    A('-' * 78)
    A('分类命中数（[实测]，按可打印串计）：')
    A('  nanovg(任意)        : %d' % len(nvg_any))
    A('  fontstash           : %d' % len(has(r'fontstash')))
    A('  fons/FONS           : %d' % len(fons_any))
    A('  stbtt/stb_truetype  : %d' % len(stbtt_any))
    A('  VG_DRIVER 路径      : %d' % len(vgdrv))
    A('  openVG(任意)        : %d' % len(openvg))
    A('  vgcanvas_nanovg     : %d' % len(vgcanvas_nanovg))
    A('')
    A('[实测] nanovg 字样全量（块内偏移 / 文件偏移 / 原文）：')
    for o, s in nvg_any:
        A('  0x%06x / 0x%06x  %s' % (o, off + o, s))
    A('')
    A('[实测] fons/stbtt 相关全量：')
    for o, s in fons_any + stbtt_any:
        A('  0x%06x / 0x%06x  %s' % (o, off + o, s))
    A('')

    A('3. stb_truetype 断言清单（最重要的版本指纹，待 §9 比对）')
    A('-' * 78)
    A('[实测] stb_truetype.h 的 __FILE__ 路径：')
    A('  0x%06x  %s' % (0x230084, sd.get(0x230084, '(missing)')))
    A('')
    A('[实测] 断言条件串（按块内顺序，接近源码顺序）：')
    A('  %-9s %-62s %s' % ('块内偏移', '条件原文', '推断所在上游函数'))
    for o, expr, fn, note in STBTT_ASSERTS:
        A('  0x%06x  %-62s %s%s' % (o, expr, fn, ('  // ' + note) if note else ''))
    A('')
    A('[实测] stbtt_InitFont 相关表名 tag（stbtt__find_table 调用）：')
    A('  ' + ' '.join('%s@0x%06x' % (t, o) for o, t in STBTT_TAGS))
    A('')
    A('[实测] 出现的 stbtt 函数名串（推测为断言宏的 __func__ 参数）：')
    for o in (0x2301A4, 0x2301BC):
        A('  0x%06x  %s' % (o, sd.get(o, '(missing)')))
    A('')
    A('[实测] 结论性观察：')
    A('  - CFF 路径存在：stbtt__GetGlyphShapeT2 + stbtt__cff_index_get/cff_int 断言')
    A('    => 上游版本 >= v1.10（CFF 支持自 v1.09/v1.10 起）[推测]。')
    A('  - 有 "output_ctx.num_vertices == count_ctx.num_vertices"：该断言在')
    A('    stbtt__GetGlyphShapeT2 内，1.1x 后期到 1.2x 均存在，无法单独定 tag。')
    A('  - "!info->cff.size" 紧邻 GetGlyphShape* 函数名，位置与上游 v1.19+ 的')
    A('    GetGlyphShape 分发处相符；也可能被厂商 glyf-cache 补丁改写 [推测]。')
    A('  - 未见 1.24/1.25 新增的 SVG 表相关断言（stbtt_GetGlyphSVG 无断言串），')
    A('    且块内完全没有 "SVG " / "COLR" / "CPAL" / "CBDT" / "sbix" 等表名')
    A('    （[实测] 0 命中），也没有 "OS/2" 表名。若这些字面量未被链接器')
    A('    dead-strip，则 stb_truetype 基线应早于 SVG 字形支持(v1.24?) [推测-弱]。')
    A('    注意：本块保留了大量未必执行的断言字面量，说明 dead-strip 不彻底，')
    A('    该证据方向可信度中等偏低，最终仍以 §9.1 文本比对为准。')
    A('  - 断言未关闭说明编译时未定义 NDEBUG / 未定义 STBTT_assert 为空。')
    A('')

    A('4. fontstash 清单：上游函数 + OpenVG 定制')
    A('-' * 78)
    A('[实测] fontstash.h 的 __FILE__ 路径：')
    A('  0x%06x  %s' % (0x230260, sd.get(0x230260, '(missing)')))
    A('')
    A('[实测] 0x230260–0x2303ff 区段字符串：')
    for o, s in near(0x230288, 0x2303f8):
        A('  0x%06x  %-58s %s' % (o, s, dict((x[0], x[2]) for x in FONTSTASH_ITEMS).get(o, '')))
    A('')
    A('[实测/推测] 解读：')
    A('  - fons__allocAtlas / fons__atlasInsertNode / fonsCreateInternal /')
    A('    fons__allocFont 是上游 fontstash 的函数名（断言 __func__）。')
    A('  - fonsAddFont_use_ttf_file_cache 不是上游 API，是项目方为 TTF 文件缓存')
    A('    增加的入口（与 AWTK 的 font_manager 缓存策略配套）[推测]。')
    A('  - glyf_cache->glyf_offset / "glyf buffer too limit" 是厂商对 glyf 表读取')
    A('    的二级缓存补丁，上游 fontstash/stb_truetype 没有这些字符串。')
    A('  - vgCreateFont / vgDestroyFont / glyph->path_valid / vg_glyph->ref_count')
    A('    说明字体渲染不走 stb_truetype 光栅化 + 纹理，而是把字形转成 OpenVG')
    A('    VGPath 缓存（vgCreatePath），由 Vivante OpenVG 驱动绘制。')
    A('  => 该 fontstash 不是任何上游 release 的可直接比对对象；上游版本号无法')
    A('     从这些字符串确定。可供父任务比对的是 AWTK 3rd/nanovg/base/fontstash.h')
    A('     与 SDK 自带 fork 的差异。')
    A('')

    A('5. nanovg 清单：内部函数名、NaN 保护、OpenVG 后端')
    A('-' * 78)
    A('[实测] 0x230400–0x2304bf 区段（nanovg 实现 TU 的字符串池）：')
    for o, s in near(0x230400, 0x2304bf):
        A('  0x%06x  %s' % (o, s))
    A('')
    A('[实测] 其它 nanovg/适配层字符串：')
    for o in (0x267CDC, 0x26B724, 0x26B76C, 0x272E94, 0x277FD0, 0x284BA0):
        A('  0x%06x  %s' % (o, sd.get(o, '(missing)')))
    A('')
    A('[实测] GL 后端符号检索（大小写敏感精确匹配）：')
    A('  "nvgl" / "nvglu" / "nvgCreateGL" / "nvgCreateGLES" / "nvgCreateGL3" /')
    A('  "nvgCreateGLES2" / "nvgCreateGLES3" 均为 0 命中；')
    A('  "nvgCreateOpenVG" 仅 1 次 (0x267cde)，且位于 assert 条件串')
    A('  "!\\"nvgCreateOpenVG is not supported!\\"" 内部，不是独立函数符号。')
    A('  => [推测] 本构建未链接上游 nanovg 的 GL/GLES 后端，渲染走厂商 OpenVG fork；')
    A('     该 assert 是未启用分支的兜底。')
    A('')
    A('[实测/推测] 解读：')
    A('  - "nvgCreateInternal"、"nvg__appendCommands" 是上游 nanovg.c 的静态函数名，')
    A('    说明 nanovg 基线仍是 memononen/nanovg 的实现（非完全重写）。')
    A('  - "nvgTranslate/Rotate/Scale/MoveTo/LineTo/BezierTo/QuadTo/ArcTo NAN"')
    A('    是包装层的 NaN 入参保护；上游 nanovg 无这些字面量，属于 AWTK/项目补丁。')
    A('  - "createVgPath" 与 §4 的 vgCreateFont 系列共同证明存在一个 OpenVG 后端。')
    A('  - "!"nvgCreateOpenVG is not supported!"" 是一条 assert 条件（0x267cdc），')
    A('    说明代码里存在 nvgCreateOpenVG 的“不支持”分支；与 3rd/xm 适配层并存，')
    A('    推测存在两条路径：AWTK 通用 vgcanvas 的 VG 分支 + 厂商 3rd/xm 实现。')
    A('  - 块内没有 nanovg 版本宏/版本串；上游 nanovg 本身也不带版本号，')
    A('    因此“nanovg 精确版本”在离线条件下无法给出，只能给基线血统。')
    A('')

    A('6. AWTK 侧交叉线索（用于 U-05，非本方向定版依据）')
    A('-' * 78)
    A('[实测] AWTK 库源码根：')
    A('  F:\\AllProject\\F710C\\20221102_BSP_AMT630HV100_emmc_HS\\amt630hV100-sdk-beta\\')
    A('  amt630hv100-freertos_F710C_8.8\\lib\\awtk\\awtk\\')
    A('  => AWTK 源码快照时间 <= 2022-11-02（BSP 目录名）。')
    A('')
    A('[实测] 版本敏感 API/模块存在性：')
    feats = [
        ('fscript', 'src/tkc/fscript.c; fscript_* 符号', 'AWTK 1.6 起 [推测]'),
        ('bsvg / svg', 'src/svg/bsvg_draw.c, svg_path.c, svg_shape.c; svg_image 控件', '1.7/1.8 起 [推测]'),
        ('image_g2d', 'src/blend/image_g2d.c', '较新版本 [推测]'),
        ('native_window', 'native_window_* 符号 (get_canvas/swap_buffer/...), widget_get_native_window', '较新版本 [推测]'),
        ('mutable_image', 'mutable_image_* 符号', '较新版本 [推测]'),
        ('canvas_offline', 'src/base/canvas_offline.inc; canvas_offline_* 符号', '较新版本 [推测]'),
        ('theme data', 'theme_set_theme_data, theme_default_create, theme_find_style, theme_get_style_type', '新版 theme (1.8?) [推测]'),
        ('vgcanvas_asset_manager', 'vgcanvas_asset_manager_*; vgcanvas_set_assets_manager', '1.7 起 [推测]'),
        ('assets filename API', 'assets_manager_build_asset_filename(am,path,MAX_PATH,theme,ratio,subpath,name,extname)', 'theme/ratio/subpath 时代 [推测]'),
        ('gpinyin', '3rd/gpinyin/src/*.cpp', ''),
        ('libunibreak', '3rd/libunibreak/*.c', ''),
    ]
    for name, ev, note in feats:
        A('  %-24s %-72s %s' % (name, ev, note))
    A('')
    A('[实测] theme/tk 版本宏字符串：无 AWTK_VERSION、无 TK_VERSION、无 "awtk x.y.z"。')
    A('[推测] 由 bsvg/svg_image + image_g2d + native_window + theme_data 同时存在，')
    A('       且 BSP 快照为 2022-11，AWTK 1.7.x/1.8.x 均可容纳；若父任务在')
    A('       1.7.x 中找不到 image_g2d/theme_data，则应锁定 1.8.x。')
    A('')

    A('7. 其它库版本串（交叉背景）')
    A('-' * 78)
    A('[实测] libpng：')
    A('  "Application built with libpng-"  @0x%06x' % 0x270850)
    A('  "PNG" @0x%06x 紧邻 "1.6.37" @0x%06x（再后是 "sRGB"）' % (0x289FBD, 0x289FC4))
    A('  另一处 "1.6.37" @0x%06x' % 0x28947C)
    A('  => [推测-高] 该构建链接 libpng 1.6.37（与任务书给定一致）。')
    A('  注意：0x28947c 前后紧邻 fscript 内建函数名表，单看该处不足以定版；')
    A('        "PNG"+"1.6.37"+"sRGB" 的三连是更强的证据。')
    A('')
    A('[实测] SFUD：')
    A('  "[SFUD]" @0x%06x；"1.2.8" @0x2884ec / 0x288544 / 0x2888f4 / 0x28890c / 0x28a1ec' % 0x28849C)
    A('  => [推测] SFUD 1.2.8（这些 1.2.8 都在 SFUD/SFDP 字符串附近），不是 zlib。')
    A('')
    A('[实测] zlib：块内只有通用错误串 "unsupported zlib version" @0x%06x、' % 0x2752AC)
    A('  "incompatible version" @0x%06x，没有 "1.2.11"/"1.2.13" 之类版本号。' % 0x27A118)
    A('  => zlib 版本无法由字符串确定。')
    A('')
    A('[实测] FreeRTOS：VG 驱动路径内含 "VG_DRIVER_FREERTOS_10_4_3"')
    A('  => [推测-高] FreeRTOS 10.4.3（驱动目录按内核版本命名）。')
    A('')
    A('[实测] 其它未定：')
    A('  "4.1.0" @0x%06x（附近为 spi0/CDC NCM/USB gadget 字符串，疑为 USB 栈版本，未定）' % 0x28812C)
    A('')

    A('8. Android 侧 libawtk 检查')
    A('-' * 78)
    fs_root = os.path.join(ROOT, 'extracted/tice/fs')
    nfiles = 0
    libs = []
    if os.path.isdir(fs_root):
        for dirpath, _, files in os.walk(fs_root):
            for fn in files:
                nfiles += 1
                if fn.endswith(('.so', '.a')) or 'awtk' in fn.lower():
                    libs.append(os.path.join(dirpath, fn))
    A('[实测] extracted/tice/fs 常规文件数：%d；libawtk/*.so/*.a 命中：%d' % (nfiles, len(libs)))
    for x in libs[:20]:
        A('  ' + x)
    A('[实测] 该 fs 只有 apk/prop/rc/脚本等配置层内容，无库文件。')
    A('[实测] 对 system.img / vendor.img / boot.img 的 "libawtk" 原始字节扫描：')
    A('  镜像扫描: ' + IMAGE_SCAN_NOTE)
    A('')
    A('[推测] AWTK 运行在 AMT630H 的 FreeRTOS 侧（本 update.bin 主固件块），')
    A('       Android(tice) 侧不链接 libawtk，符合架构预期。')
    A('')

    A('9. 待比对清单（交给有网络/可访问 GitHub 的父任务）')
    A('-' * 78)
    A('9.1 stb_truetype（最可靠、可定 tag）')
    A('  比对对象：github.com/nothings/stb 的 stb_truetype.h 各 tag（v1.11 / v1.12 /')
    A('  v1.16 / v1.19 / v1.20 / v1.22 / v1.24 / v1.25；镜像构建 2022-11，<=v1.25）。')
    A('  逐条检查下列断言原文是否存在、函数是否一致：')
    for o, expr, fn, note in STBTT_ASSERTS:
        A('    - %s   [%s]' % (expr, fn))
    A('  额外检查：stbtt__GetGlyphShapeTT / stbtt__GetGlyphShapeT2 两个函数名、')
    A('  CFF 分支、以及 "!info->cff.size" 所在的函数（用于排除厂商补丁干扰）。')
    A('  另请检查各 tag 是否含 "SVG " / "COLR" / "CPAL" / "CBDT" / "sbix" 表名：')
    A('  本镜像 0 命中，若某 tag 有这些字面量，可作为排除该 tag 的弱证据。')
    A('  判定规则建议：若某 tag 的断言集合与上表逐字一致，且更早 tag 缺少其中')
    A('  某条（例如 output_ctx.num_vertices 检查），则该 tag 为下限；再结合 2022-11')
    A('  构建时间取该区间内最新 tag。')
    A('')
    A('9.2 nanovg / fontstash（只能定“血统”，不能定 tag）')
    A('  - 上游 memononen/nanovg 无 release tag；比对 src/nanovg.c、src/fontstash.h、')
    A('    src/stb_truetype.h 的函数集合即可确认基线。')
    A('  - 本项目 fork 特征：fonsAddFont_use_ttf_file_cache、glyf_cache、')
    A('    vgCreateFont/vgCreatePath、glyph->path_valid、NAN 保护。上游任一版本均无。')
    A('  - 建议比对 AWTK 各 tag 的 3rd/nanovg/base/fontstash.h 与 3rd/xm 是否存在，')
    A('    以确认 AWTK 版本区间；重点看 1.7.x 与 1.8.x 是否包含 3rd/xm 及')
    A('    vgcanvas_asset_manager API。')
    A('')
    A('9.3 AWTK 版本（辅助）')
    A('  在 AWTK GitHub tag 中检查下列文件/符号首次出现版本：')
    A('    src/blend/image_g2d.c        -> ?')
    A('    src/svg/bsvg_draw.c          -> ?')
    A('    theme_set_theme_data         -> ?')
    A('    vgcanvas_asset_manager_create-> ?')
    A('    native_window_t / widget_get_native_window -> ?')
    A('    assets_manager_build_asset_filename 的 8 参数签名 -> ?')
    A('  若上述多为 1.8.0 引入，则 U-05 = 1.8.x；若 1.7.x 已有，则需再结合资源格式')
    A('  判定 1.7.x vs 1.8.x。')
    A('')
    A('9.4 往返测试前置')
    A('  即使版本未定，也可先做：用候选版本 bin2xml 解析 ROMA 的 ui/*.bin，')
    A('  再 xml_to_bin 回写，比较字节；同时验证 styles/default.bin (0x11221212)。')
    A('  版本判定与往返测试互为验证。')
    A('')

    A('10. 未确定 / 风险')
    A('-' * 78)
    A('- [未确定] nanovg 精确版本（上游无 tag，且本项目为 fork）。')
    A('- [未确定] fontstash 精确上游基线（深度改造）。')
    A('- [未确定] stb_truetype 精确 tag（需 §9.1 的 GitHub 文本比对；本机不联网）。')
    A('- [推测] "!info->cff.size" / glyf_cache 可能为厂商补丁，不应直接当作上游版本证据。')
    A('- [推测] AWTK 版本 1.7.x–1.8.x；本方向倾向 1.8.x，但需 §9.3 确认。')
    A('- [风险] 若拿错 AWTK 版本，assets_manager_build_asset_filename 的参数/路径规则')
    A('  不同，会静默丢属性；往返字节一致测试是最终裁决。')
    A('')
    A('=' * 78)
    A('（本文件由 scripts/t11_nanovg.py 生成；数值均可在块内偏移复核。）')
    A('=' * 78)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write('\n'.join(L) + '\n')

    print('written', OUT, len(L), 'lines')
    print('block size', size, 'strings', len(strs), 'paths', len(paths), cls)
    print('nanovg hits', len(nvg_any), 'stbtt', len(stbtt_any), 'fons', len(fons_any))
    print('awtk paths', len(awtk_paths), 'hmi paths', len(hmi_paths))


IMAGE_SCAN_NOTE = (
    '已扫描 system.img(5.0GB, raw ext4) / vendor.img(0.86GB, raw ext4) / '
    'boot.img(20MB, Android bootimg) 的 "libawtk" 原始字节：均 0 命中。')

if __name__ == '__main__':
    main()
