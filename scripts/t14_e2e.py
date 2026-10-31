#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t14_e2e.py —— T14 场景 A/B/C 端到端验证

A: 替换同大小 PNG（ROMA 大小不变）
B: 替换不同大小 PNG（ROMA 变大/变小，UPDF 条目与总长要跟着变）
C: 改 UI 布局后替换 assets/default/raw/ui/home_window.bin

全部在 /tmp 下进行，原始包只读。
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from updf_checksum import calc_updf, calc_bani, calc_roma, parse_updf_entries, find_entry
from roma_repack import parse_roma

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, 'extracted/instrument/v1_09/update.bin')
MCU = os.path.join(ROOT, 'extracted/instrument/v1_09/mcuapp.bin')
IMG = 'assets/default/raw/images/xx/'


def roma_files(data):
    off, size = find_roma(data)
    blk = data[off:off + size]
    m = parse_roma(blk)
    return off, size, {e['name']: blk[e['offset']:e['offset'] + e['size']] for e in m['entries']}, m


def find_roma(data):
    e = find_entry(parse_updf_entries(data), 'ROMA')
    return e['offset'], e['size']


def check_crc(data):
    return dict(updf=calc_updf(data)[0] == calc_updf(data)[1],
                bani=calc_bani(data)[0] == calc_bani(data)[1],
                roma=calc_roma(data)[0] == calc_roma(data)[1])


def run_build(tmp, repl, tag):
    out = os.path.join(tmp, tag)
    cmd = [sys.executable, os.path.join(ROOT, 'scripts/build_instrument.py'),
           '--base', BASE, '--mcuapp', MCU, '--out-dir', out]
    for k, v in repl.items():
        cmd += ['--replace', '%s=%s' % (k, v)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout.strip().replace('\n', '\n    '))
    if r.returncode != 0:
        print('  build 失败:\n', r.stderr[-2000:])
        raise SystemExit(1)
    return open(os.path.join(out, 'update.bin'), 'rb').read(), out


def compare(base_data, new_data, changed):
    ob, osz, ofiles, om = roma_files(base_data)
    nb, nsz, nfiles, nm = roma_files(new_data)
    diff = [k for k in ofiles if ofiles[k] != nfiles.get(k)]
    missing = set(ofiles) - set(nfiles)
    extra = set(nfiles) - set(ofiles)
    print('  ROMA: 0x%X -> 0x%X (%+d)  条目 %d -> %d' % (osz, nsz, nsz - osz, om['count'], nm['count']))
    print('  文件差异: %d 个 %s' % (len(diff), diff[:3]))
    print('  缺失/多余: %s / %s' % (sorted(missing)[:3] or '无', sorted(extra)[:3] or '无'))
    ok = set(diff) == set(changed) and not missing and not extra
    print('  其余文件逐字节一致: %s' % ('OK' if ok else 'FAIL'))
    return ok, nsz


def main():
    tmp = tempfile.mkdtemp(prefix='t14_')
    base = open(BASE, 'rb').read()
    print('基线 %d 字节, ROMA 0x%X' % (len(base), find_roma(base)[1]))

    # ---- 场景 A：同大小替换
    print('\n=== 场景 A: 同大小 PNG 替换 ===')
    ob, _, of, _ = roma_files(base)
    # 自动找一对「同大小、内容不同」的小 PNG（同大小组里不少，但要按 md5 排除逐字节相同的）
    import hashlib
    groups = {}
    for n, v in of.items():
        if n.endswith('.png') and 100 <= len(v) <= 5000:
            groups.setdefault(len(v), []).append(n)
    dst_a = src_a = None
    for sz, names in sorted(groups.items()):
        md = {n: hashlib.md5(of[n]).digest() for n in names}
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                if md[names[i]] != md[names[j]]:
                    dst_a, src_a = names[i], names[j]
                    break
            if dst_a:
                break
        if dst_a:
            break
    if not dst_a:
        raise SystemExit('找不到同大小且内容不同的 PNG 对')
    print('  目标 %s (%d B) <- %s (%d B)'
          % (dst_a, len(of[dst_a]), src_a, len(of[src_a])))
    assert len(of[dst_a]) == len(of[src_a])
    p_src = os.path.join(tmp, 'a_src.png')
    open(p_src, 'wb').write(of[src_a])
    new, _ = run_build(tmp, {dst_a: p_src}, 'A')
    okA, _ = compare(base, new, [dst_a])
    crc = check_crc(new)
    print('  三处 CRC: %s' % crc)
    print('  总长度: %d -> %d' % (len(base), len(new)))
    okA = okA and all(crc.values()) and len(new) == len(base)
    print('  场景 A: %s' % ('PASS ✅' if okA else 'FAIL ❌'))

    # ---- 场景 B：不同大小替换
    print('\n=== 场景 B: 不同大小 PNG 替换 ===')
    src_b = IMG + 'PWRbarN.png'
    print('  目标 %s (%d B) <- %s (%d B)' % (dst_a, len(of[dst_a]), src_b, len(of[src_b])))
    p_src_b = os.path.join(tmp, 'b_src.png')
    open(p_src_b, 'wb').write(of[src_b])
    newB, _ = run_build(tmp, {dst_a: p_src_b}, 'B')
    okB, nszB = compare(base, newB, [dst_a])
    crcB = check_crc(newB)
    total = struct.unpack_from('<I', newB, 8)[0]
    roma_e = find_entry(parse_updf_entries(newB), 'ROMA')
    print('  三处 CRC: %s' % crcB)
    print('  UPDF total=0x%X 实际=%d %s' % (total, len(newB), 'OK' if total == len(newB) else 'FAIL'))
    print('  UPDF 条目 ROMA size=0x%X 实际=0x%X %s'
          % (roma_e['size'], nszB, 'OK' if roma_e['size'] == nszB else 'FAIL'))
    okB = (okB and all(crcB.values()) and total == len(newB)
           and roma_e['size'] == nszB)
    print('  场景 B: %s' % ('PASS ✅' if okB else 'FAIL ❌'))

    # ---- 场景 C：改 UI 布局
    print('\n=== 场景 C: 改 UI 布局 ===')
    ui_path = 'assets/default/raw/ui/home_window.bin'
    p_ui = os.path.join(tmp, 'home.bin')
    open(p_ui, 'wb').write(of[ui_path])
    out_ui = os.path.join(tmp, 'home_edit.bin')
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts/awtk_bin2bin.py'),
                        p_ui, '--set-layout', '0/0/2', '111,222,333,444',
                        '--out', out_ui], capture_output=True, text=True)
    if r.returncode != 0:
        print('  awtk_bin2bin 失败:', r.stderr[-800:])
        return 1
    print('  ' + r.stdout.strip().splitlines()[-1])
    newC, _ = run_build(tmp, {ui_path: out_ui}, 'C')
    okC, _ = compare(base, newC, [ui_path])
    crcC = check_crc(newC)
    print('  三处 CRC: %s' % crcC)
    # 解回来确认布局改动还在
    nb, _, nf, _ = roma_files(newC)
    p_back = os.path.join(tmp, 'back.bin')
    open(p_back, 'wb').write(nf[ui_path])
    from awtk_bin2bin import parse as bparse
    nodes, _ = bparse(nf[ui_path])
    n2 = nodes[0]['children'][0]['children'][2]
    lay = (n2['x'], n2['y'], n2['w'], n2['h'])
    print('  解包后 0/2 布局: %s %s' % (lay, 'OK' if lay == (111, 222, 333, 444) else 'FAIL'))
    okC = okC and all(crcC.values()) and lay == (111, 222, 333, 444)
    print('  场景 C: %s' % ('PASS ✅' if okC else 'FAIL ❌'))

    print('\n汇总: A=%s B=%s C=%s' % (okA, okB, okC))
    print('临时目录: %s' % tmp)
    return 0 if (okA and okB and okC) else 1


if __name__ == '__main__':
    sys.exit(main())
