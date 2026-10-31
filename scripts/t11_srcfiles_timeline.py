#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t11_srcfiles_timeline.py —— T11 方向：AWTK 源文件名 → 版本时间线证据

从 extracted/instrument/v1_09/update.bin 的主固件块（文件偏移见头部 +0x1c，
长度见 +0x20）中提取全部 Windows 绝对源文件路径，按构建树分类：

  awtk_core    F:\\AllProject\\...\\lib\\awtk\\awtk\\src\\...     （AWTK 本体）
  awtk_3rd     F:\\AllProject\\...\\lib\\awtk\\awtk\\3rd\\...     （AWTK 捆绑三方库）
  nanovg       E:\\proj\\HMI\\SW\\HMI_AWTK_SDK\\nanovg\\...       （nanovg 头）
  vivante      E:\\proj\\HMI\\SW\\HMI_AWTK_SDK\\VG_DRIVER_...    （Vivante OpenVG，排除）
  bsp_freertos F:\\1_Project\\F411S\\...                          （BSP/FreeRTOS，排除）
  app          其他（主程序文件）

输出：
  docs/analysis/logs/T11-awtk-srcfiles.txt       AWTK 侧完整文件集合（一行一个，
                                                相对 awtk/ 或 nanovg/ 根）
  docs/analysis/logs/T11-srcfiles-all.txt        全部 136 条完整路径 + 分类 + 偏移
  docs/analysis/logs/T11-srcfile-timeline.txt    逐文件版本判断（[推测]）+ 说明

注意：本脚本完全离线；版本判断来自脚本内人工知识表，均标 [推测]。
"""
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'docs/analysis/logs')

PATH_RE = re.compile(
    rb'[A-Za-z]:\\[\x20-\x7e]{3,260}?\.(?:cpp|cc|hpp|inc|c|h)(?![A-Za-z0-9_])'
)

# 版本判断（AWTK 本体 + 捆绑库）。置信度：高/中/低。
# 说明：这是“我自己的 AWTK 知识”，未联网核对，全部为 [推测]。
TIMELINE = {
    # ---- AWTK 核心，长期存在 ----
    'src/awtk_global.c': ('1.0+', '高', '全局初始化/主循环入口，1.0 起就有'),
    'src/base/widget.c': ('1.0+', '高', '控件基类，1.0 起'),
    'src/base/canvas.c': ('1.0+', '高', '画布基类，1.0 起'),
    'src/base/bitmap.c': ('1.0+', '高', '位图，1.0 起'),
    'src/widgets/button.c': ('1.0+', '高', 'button 控件，1.0 起'),
    'src/widgets/edit.c': ('1.0+', '高', 'edit 控件，1.0 起'),
    'src/ui_loader/ui_loader_xml.c': ('1.0+', '高', 'XML UI 加载器，最早期就有'),
    'src/layouters/self_layouter_default.c': ('1.0+', '高', '默认 self layouter'),
    'src/layouters/children_layouter_default.c': ('1.0+（目录后重组）', '中',
                                                  '早期在 src/base，layouters/ 目录为后期重构'),
    'src/layouters/self_layouter_menu.c': ('1.2 前后', '低', '菜单弹出定位 layouter，早期文件'),
    'src/ext_widgets/scroll_view/scroll_bar.c': ('1.2 前后', '低', '滚动条，早期 ext_widgets'),
    'src/tkc/utf8.c': ('1.0+（1.6 前后移入 tkc/）', '中', 'UTF-8 工具'),
    'src/tkc/value.c': ('1.0+（1.6 前后移入 tkc/）', '中', '值类型'),
    'src/tkc/mem_pool.h': ('1.0+', '中', '内存池'),
    # ---- 1.4–1.6 加入 ----
    'src/ext_widgets/mledit/mledit.c': ('1.4+', '中', '多行编辑控件，较早期的 ext_widgets'),
    'src/base/text_edit.c': ('1.4/1.5 从 edit 拆出', '低', '文本编辑逻辑拆分'),
    'src/base/system_info.c': ('1.5+', '低', '设备/系统信息'),
    'src/base/asset_loader_default.c': ('1.5+（asset_loader 抽象引入后）', '中',
                                        'asset_loader_* 抽象是 1.5 时代重构'),
    'src/ext_widgets/file_browser/file_browser.c': ('1.5+', '中', '文件浏览器控件'),
    'src/ext_widgets/keyboard/candidates.c': ('1.5+', '中', '输入法候选词，和 gpinyin 一起出现'),
    '3rd/gpinyin/src/dicttrie.cpp': ('1.5+（输入法集成）', '中', 'AWTK 捆绑的 Google 拼音'),
    '3rd/gpinyin/src/lpicache.cpp': ('1.5+（输入法集成）', '中', '同上'),
    '3rd/gpinyin/src/matrixsearch.cpp': ('1.5+（输入法集成）', '中', '同上'),
    '3rd/gpinyin/src/spellingtrie.cpp': ('1.5+（输入法集成）', '中', '同上'),
    '3rd/libunibreak/unibreakdef.c': ('1.5/1.6+（换行算法）', '中', 'libunibreak 集成'),
    '3rd/libunibreak/linebreak.c': ('1.5/1.6+（换行算法）', '中', '同上'),
    '3rd/libunibreak/wordbreak.c': ('1.5/1.6+（换行算法）', '中', '同上'),
    'src/base/canvas_offline.inc': ('1.5/1.6（离线画布）', '低', 'canvas_offline 实现片段'),
    'src/tkc/tck_utils.c': ('1.6+（tkc/ 目录拆分）', '中',
                            '文件名拼写固定为 tck_utils，是 tkc 重构产物'),
    'src/tkc/fscript.c': ('1.6+', '高', 'FScript 脚本引擎，1.6 引入'),
    'src/ext_widgets/scroll_view/children_layouter_list_view.c': ('1.6+', '中',
                                                                  'list_view 专用 children layouter'),
    'src/window_animators/window_animator_common.c': ('1.6/1.7（窗口动画重构）', '中',
                                                      '把各动画公共逻辑抽出的新文件'),
    'src/window_manager/window_manager_default.c': ('1.6/1.7（WM 抽象拆分）', '中',
                                                    'window_manager.c + default 实现拆分'),
    'src/base/assets_manager.c': ('1.0+（1.5 后按 theme/ratio/subpath 重构）', '中',
                                  '文件本身很早，但断言里的 build_asset_filename 为重构后形态'),
    'src/base/window_manager.c': ('1.0+', '中', '文件本身很早，后期与 default 实现拆分'),
    # ---- 1.7/1.8 才有的新特性 ----
    'src/svg/svg_path.c': ('1.7+', '中', 'SVG 子系统'),
    'src/svg/svg_shape.c': ('1.7+', '中', 'SVG 子系统'),
    'src/svg/bsvg_draw.c': ('1.7+（bsvg 二进制 SVG）', '中', 'SVG/bsvg 渲染'),
    'src/blend/image_g2d.c': ('1.7/1.8', '低', 'G2D 硬件加速 blend'),
    'src/tkc/mem_allocator_lock.h': ('1.7/1.8（内存分配器重构）', '中',
                                     'mem_allocator 多实现体系'),
    'src/tkc/mem_allocator_composite.h': ('1.7/1.8（内存分配器重构）', '中', '同上'),
    'src/tkc/general_factory.h': ('1.7/1.8（通用工厂重构）', '低', 'general_factory 模板'),
    # ---- 厂商私货 ----
    '3rd/xm/src/vgcanvas_nanovg_vg.c': ('非上游文件', '高',
                                        'AWTK 3rd/xm 厂商后端（nanovg 字体 + Vivante OpenVG），不能用于对上游定版'),
    'vendor/nanovg/stb_truetype.h': ('随 nanovg 打包', '高', '字体光栅化头，版本随 nanovg 而非 AWTK'),
    'vendor/nanovg/fontstash.h': ('随 nanovg 打包', '高', '字体图集头，同上'),
}


def load_block(path):
    with open(path, 'rb') as f:
        d = f.read()
    off = struct.unpack_from('<I', d, 0x1c)[0]
    size = struct.unpack_from('<I', d, 0x20)[0]
    return d, d[off:off + size], off, size


def classify(p):
    pl = p.lower()
    if 'vg_driver_freertos' in pl or 'vivante_gal' in pl:
        return 'vivante'
    if '\\lib\\awtk\\awtk\\3rd\\' in pl:
        return 'awtk_3rd'
    if '\\lib\\awtk\\awtk\\' in pl:
        return 'awtk_core'
    if '\\hmi_awtk_sdk\\nanovg\\' in pl:
        return 'nanovg'
    if '\\1_project\\' in pl:
        if '\\app\\' in pl or pl.endswith('\\main.c'):
            return 'app'
        return 'bsp_freertos'
    if 'freertos' in pl or 'arkmicrofiles' in pl:
        return 'bsp_freertos'
    return 'app'


def relpath(p, cat):
    if cat in ('awtk_core', 'awtk_3rd'):
        i = p.lower().index('\\lib\\awtk\\awtk\\')
        return p[i + len('\\lib\\awtk\\awtk\\'):].replace('\\', '/')
    if cat in ('nanovg',):
        i = p.lower().index('\\hmi_awtk_sdk\\nanovg\\')
        return 'nanovg/' + p[i + len('\\hmi_awtk_sdk\\nanovg\\'):].replace('\\', '/')
    return p.replace('\\', '/')


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, 'extracted/instrument/v1_09/update.bin')
    d, blk, off, size = load_block(path)
    print(f'主固件块: 文件偏移 {off:#x}, 大小 {size} ({size:,} B)')

    found = {}
    for m in PATH_RE.finditer(blk):
        p = m.group().decode('latin1')
        if p not in found:
            found[p] = m.start()

    rows = []
    for p, o in found.items():
        cat = classify(p)
        rows.append((o, cat, p, relpath(p, cat)))
    rows.sort()

    os.makedirs(LOG, exist_ok=True)

    # 1) 全部路径
    allf = os.path.join(LOG, 'T11-srcfiles-all.txt')
    with open(allf, 'w') as f:
        f.write('# offset\tcategory\tfull_path\n')
        for o, cat, p, rel in rows:
            f.write(f'{o:08x}\t{cat}\t{p}\n')

    # 2) AWTK 侧集合（awtk_core + awtk_3rd + nanovg）
    awtk_rows = [(o, cat, p, rel) for (o, cat, p, rel) in rows
                 if cat in ('awtk_core', 'awtk_3rd', 'nanovg')]
    awtk_rows.sort(key=lambda r: r[3])
    setf = os.path.join(LOG, 'T11-awtk-srcfiles.txt')
    with open(setf, 'w') as f:
        for o, cat, p, rel in awtk_rows:
            f.write(rel + '\n')

    # 3) 逐文件时间线
    tlf = os.path.join(LOG, 'T11-srcfile-timeline.txt')
    with open(tlf, 'w') as f:
        f.write('# rel_path\tcategory\toffset\t引入/存在版本[推测]\t置信度\t说明\n')
        for o, cat, p, rel in awtk_rows:
            key = rel
            if cat == 'nanovg':
                key = 'vendor/' + rel
            guess, conf, note = TIMELINE.get(key, ('?', '低', ''))
            f.write(f'{rel}\t{cat}\t{o:08x}\t{guess}\t{conf}\t{note}\n')
        f.write('\n# ===== 汇总 =====\n')
        f.write('# 下限：[推测] fscript.c + tkc/ + children_layouter_list_view + '
                'asset_loader_default + canvas_offline ⇒ 不早于 1.5/1.6\n')
        f.write('# 高版本特征：[推测] svg/(bsvg) + image_g2d + window_manager_default + '
                'window_animator_common + mem_allocator_composite/lock + general_factory\n')
        f.write('# 结论：1.7.x–1.8.x，主候选 1.8.x（置信度 中；离线知识，未联网核对 tag）\n')
        f.write('# 不确定性：若上述重构在 1.6.x 已存在则 1.6.x 不能排除；'
                '厂商私有 3rd/xm 无法对上游定版\n')

    # 统计
    byc = {}
    for o, cat, p, rel in rows:
        byc[cat] = byc.get(cat, 0) + 1
    print('唯一完整路径:', len(rows))
    for k in ('awtk_core', 'awtk_3rd', 'nanovg', 'vivante', 'bsp_freertos', 'app'):
        print(f'  {k:12s} {byc.get(k, 0)}')
    print('AWTK 侧文件集合:', len(awtk_rows), '->', setf)
    print('时间线:', tlf)
    print('全量:', allf)

    # 未被知识表覆盖的 AWTK 文件（提醒补表）
    missing = [rel for o, cat, p, rel in awtk_rows
               if TIMELINE.get(('vendor/' + rel) if cat == 'nanovg' else rel) is None]
    if missing:
        print('未覆盖文件:', missing)


if __name__ == '__main__':
    main()
