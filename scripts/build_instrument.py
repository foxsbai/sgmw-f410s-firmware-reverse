#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_instrument.py —— 仪表升级包端到端流水线

把「改资源 → 重打包 ROMA → 重组 update.bin → 修三处 CRC → 重打 instrument.zip → 生成 md5.txt」
串成一条命令。

用法:
  python3 scripts/build_instrument.py \
      --base extracted/instrument/v1_09/update.bin \
      --mcuapp extracted/instrument/v1_09/mcuapp.bin \
      --replace assets/default/raw/images/xx/ADAS_ACCSetB.png=/tmp/new.png \
      --out-dir /tmp/build

  # 也可以直接用已改好的 ROMA 目录
  python3 scripts/build_instrument.py --base <update.bin> --mcuapp <mcuapp.bin> \
      --roma-dir /tmp/roma_edited --out-dir /tmp/build

输出（与原包 update/ 目录结构一致）:
  <out-dir>/update/update.bin              重组后的 UPDF（仅 --keep-loose 时落地）
  <out-dir>/update/instrument.zip          含 update.bin + mcuapp.bin
  <out-dir>/update/md5.txt                 instrument.zip 的 MD5，32 位大写、无文件名、无换行
  <out-dir>/update/instrument_versions.txt "SW:<version>"，无换行
  <out-dir>/update/update_config.txt       CRLF + 制表符，格式与原包逐字节同风格

update_config 字段定论（T15，见 docs/analysis/T15-update-config.md）:
  ecuName   比较用 equalsIgnoreCase("ICsystem") → ICsystem / ICSystem 都行
  超时键     fastjson 1.2.61 的 smartMatch 走小写哈希 → timeNeeded / TimeNeeded 都行
  正确写法   "errorContinue"（注意不是原包里的拼写错误 "erorContinue"，
             那个键会被静默忽略；值为 false 时无差别，为 true 时才会出问题）
"""
import argparse
import hashlib
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from updf_checksum import crc32_mpeg2, calc_updf, calc_bani, calc_roma, parse_updf_entries, find_entry
from roma_repack import parse_roma, build_roma, set_crc, rewrap_updf, find_roma


def replace_in_roma(data, repl):
    """repl: dict {roma_path: new_bytes}；返回新的 update.bin 字节。"""
    off, size = find_roma(data)
    blk = data[off:off + size]
    m = parse_roma(blk)
    names = {e['name'] for e in m['entries']}
    missing = [k for k in repl if k not in names]
    if missing:
        raise SystemExit('ROMA 里没有: %s' % missing)
    items = []
    for e in m['entries']:
        blob = repl[e['name']] if e['name'] in repl else blk[e['offset']:e['offset'] + e['size']]
        items.append((e['name'], blob))
    new_roma = set_crc(build_roma(items))
    return rewrap_updf(data, new_roma)


def fix_all_crc(data):
    """BANI -> ROMA -> UPDF，由内到外。返回新字节。"""
    out = bytearray(data)
    b = find_entry(parse_updf_entries(data), 'BANI')
    if b:
        off, size = b['offset'], b['size']
        struct.pack_into('<I', out, off + 0x24, 0)
        struct.pack_into('<I', out, off + 0x24, crc32_mpeg2(bytes(out[off:off + size])))
    r = find_entry(parse_updf_entries(data), 'ROMA')
    if r:
        off, size = r['offset'], r['size']
        struct.pack_into('<I', out, off + 0x0C, 0)
        struct.pack_into('<I', out, off + 0x0C, crc32_mpeg2(bytes(out[off:off + size])))
    struct.pack_into('<I', out, 0x0C, 0)
    struct.pack_into('<I', out, 0x0C, crc32_mpeg2(bytes(out)))
    return bytes(out)


def selfcheck(path):
    d = open(path, 'rb').read()
    ok = True
    u, us, _ = calc_updf(d)
    b, bs, _, _ = calc_bani(d)
    r, rs, _, _ = calc_roma(d)
    for name, calc, stored in (('UPDF', u, us), ('BANI', b, bs), ('ROMA', r, rs)):
        good = calc == stored
        ok = ok and good
        print('  自检 %-4s 计算 0x%08X 存储 0x%08X  %s'
              % (name, calc, stored, 'OK' if good else 'FAIL'))
    total = struct.unpack_from('<I', d, 8)[0]
    print('  自检 total_size: 头=0x%X 实际=0x%X %s'
          % (total, len(d), 'OK' if total == len(d) else 'FAIL'))
    return ok


# ---------------------------------------------------------------- update_config

CONFIG_FIELDS = ['ecuName', 'sourceVersion', 'targetVersion', 'index', 'retry',
                 'errorContinue', 'upgradeFile', 'rollbackFile', 'timeNeeded']


def gen_config(ecu_name='ICsystem', target_version='V1.09', time_needed=15,
               part_numbers=('*', '0000'), upgrade_file='instrument.zip'):
    """按原包的排版（CRLF + 制表符 + 那行 "\t \t" 空行）生成 update_config.txt。"""
    pn = ','.join('"%s"' % x for x in part_numbers)
    lines = [
        '{',
        '\t"ecus": [',
        '\t\t{',
        '\t\t\t"ecuName": "%s",' % ecu_name,
        '\t\t\t"sourceVersion": "*",',
        '\t\t\t"targetVersion": "%s",' % target_version,
        '\t\t\t"index": 1,',
        '\t\t\t"retry": 1,',
        '\t\t\t"errorContinue": false,',
        '\t\t\t"upgradeFile": "%s",' % upgrade_file,
        '\t\t\t"rollbackFile": "",',
        '\t\t\t"timeNeeded": "%d"' % int(time_needed),
        '\t\t}',
        '\t \t',
        '\t],',
        '\t"partNumber":[%s]' % pn,
        '}',
        '',
    ]
    return '\r\n'.join(lines)


def check_config_text(text):
    """返回 (ok, [问题], [建议])。只做字段级检查，不判断版本能否升级。"""
    import json
    problems, hints = [], []
    try:
        obj = json.loads(text)
    except Exception as e:
        return False, ['JSON 解析失败: %s' % e], []
    ecus = obj.get('ecus')
    if not isinstance(ecus, list) or not ecus:
        return False, ['缺少 ecus 数组'], []
    if 'partNumber' not in obj:
        problems.append('缺少 partNumber（车端会判 "manifest partNumber字段缺失"）')
    else:
        # UsbUpdateTips.checkPartNumber()：ecus 里有 display 直接放行；
        # 否则 partNumber[0] == "*" 才无条件放行，再否则要求 persist.PartNum 精确命中某一项。
        has_display = any((e.get('ecuName') or '').lower() == 'display' for e in ecus)
        pn = obj.get('partNumber')
        if not has_display:
            if not isinstance(pn, list) or not pn:
                problems.append('partNumber 为空数组：checkPartNumber() 会走到精确比对并失败，'
                                '建议写 ["*","0000"]')
            else:
                first = pn[0]
                if first is None or first == '':
                    problems.append(
                        'partNumber[0] 为空：车端 checkPartNumber() 要求首项为 "*" 才会无条件放行；'
                        '否则退化为"要求 persist.PartNum 精确等于其中一项"，大概率不匹配。'
                        '建议写 ["*","0000"]')
                elif first != '*':
                    hints.append('partNumber[0]="%s"：不是 "*"，会走精确比对；'
                                 '确认 persist.PartNum 在列表内' % first)
    for i, e in enumerate(ecus):
        tag = 'ecus[%d]' % i
        name = e.get('ecuName')
        if name is None:
            problems.append('%s 缺少 ecuName' % tag)
        elif name.lower() == 'icsystem' and name != 'ICsystem':
            hints.append('%s ecuName="%s"：车端用 equalsIgnoreCase，能工作；'
                         '建议写规范值 "ICsystem"' % (tag, name))
        elif name not in ('ICsystem', 'ICDisplay', 'display', 'soc', 'mcu', 'antares'):
            problems.append('%s ecuName="%s" 不在车端支持列表 '
                            '{soc,mcu,display,ICsystem,ICDisplay,antares}' % (tag, name))
        if 'timeNeeded' not in e:
            if 'TimeNeeded' in e:
                hints.append('%s 用了 "TimeNeeded"：fastjson 1.2.61 会按小写智能匹配到 '
                             'timeNeeded，能工作；建议统一写 "timeNeeded"' % tag)
            else:
                problems.append('%s 缺少 timeNeeded（会静默取默认值 0，预计用时显示为 0）' % tag)
        if 'erorContinue' in e:
            hints.append('%s 用了拼写错误的历史键 "erorContinue"：该键会被静默忽略，'
                         '真正的字段是 "errorContinue"' % tag)
        for k in ('sourceVersion', 'targetVersion', 'index', 'retry',
                  'upgradeFile', 'rollbackFile'):
            if k not in e:
                problems.append('%s 缺少 %s' % (tag, k))
    return (not problems), problems, hints


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', help='原始 update.bin（--check-config 时可省略）')
    ap.add_argument('--mcuapp', help='mcuapp.bin（--check-config 时可省略）')
    ap.add_argument('--replace', action='append', default=[], metavar='ROMA_PATH=FILE')
    ap.add_argument('--roma-dir', help='用该目录的整体内容替换 ROMA（按原顺序）')
    ap.add_argument('--out-dir', help='输出目录（--check-config 时可省略）')
    ap.add_argument('--check-config', metavar='FILE', help='仅校验配置并退出')
    ap.add_argument('--target-version', help='写进 update_config.txt 的 targetVersion')
    ap.add_argument('--ecu-name', default='ICsystem')
    ap.add_argument('--time-needed', type=int, default=15)
    ap.add_argument('--part-number', action='append', default=None,
                    help='可重复，默认 "*" 与 "0000"')
    ap.add_argument('--keep-loose', action='store_true', help='额外在 update/ 下留 update.bin')
    a = ap.parse_args()

    if not a.check_config and not (a.base and a.mcuapp and a.out_dir):
        ap.error('构建模式需要 --base / --mcuapp / --out-dir')

    if a.check_config:
        txt = open(a.check_config, 'rb').read().decode('utf-8', 'replace')
        ok, probs, hints = check_config_text(txt)
        print('配置: %s' % a.check_config)
        for x in probs:
            print('  [错误] %s' % x)
        for x in hints:
            print('  [建议] %s' % x)
        if ok and not hints:
            print('  ✅ 字段名全部规范')
        elif ok:
            print('  ✅ 可工作（有可改进项，见上）')
        return 0 if ok else 1

    os.makedirs(a.out_dir, exist_ok=True)
    data = open(a.base, 'rb').read()
    print('基线: %s (%d 字节)' % (a.base, len(data)))

    repl = {}
    for spec in a.replace:
        path, f = spec.split('=', 1)
        repl[path] = open(f, 'rb').read()
        print('替换 %s <- %s (%d 字节)' % (path, f, len(repl[path])))

    if a.roma_dir:
        off, size = find_roma(data)
        m = parse_roma(data[off:off + size])
        for e in m['entries']:
            p = os.path.join(a.roma_dir, e['name'])
            if os.path.exists(p):
                repl[e['name']] = open(p, 'rb').read()
        print('从目录载入 %d 个文件' % len(repl))

    if repl:
        data = replace_in_roma(data, repl)
        print('ROMA 重组完成: update.bin %d 字节' % len(data))

    data = fix_all_crc(data)
    updir = os.path.join(a.out_dir, 'update')
    os.makedirs(updir, exist_ok=True)
    upd = os.path.join(updir, 'update.bin') if a.keep_loose else os.path.join(a.out_dir, '.update.bin')
    open(upd, 'wb').write(data)
    print('写出 %s' % upd)

    mcu_src = a.mcuapp
    mcu_dst = os.path.join(a.out_dir, '.mcuapp.bin')
    open(mcu_dst, 'wb').write(open(mcu_src, 'rb').read())

    zpath = os.path.join(updir, 'instrument.zip')
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(mcu_dst, 'mcuapp.bin')
        z.write(upd, 'update.bin')
    print('写出 %s (%d 字节)' % (zpath, os.path.getsize(zpath)))

    md5 = hashlib.md5(open(zpath, 'rb').read()).hexdigest().upper()
    mpath = os.path.join(updir, 'md5.txt')
    open(mpath, 'w').write(md5)          # 无文件名、无换行，与原包一致
    print('写出 %s: %s' % (mpath, md5))

    if a.target_version:
        vpath = os.path.join(updir, 'instrument_versions.txt')
        open(vpath, 'w').write('SW:%s' % a.target_version)
        print('写出 %s: SW:%s' % (vpath, a.target_version))
        cfg = gen_config(a.ecu_name, a.target_version, a.time_needed,
                         tuple(a.part_number or ('*', '0000')))
        cpath = os.path.join(updir, 'update_config.txt')
        open(cpath, 'wb').write(cfg.encode('utf-8'))
        print('写出 %s (%d 字节, CRLF)' % (cpath, len(cfg.encode('utf-8'))))
        cok, probs, hints = check_config_text(cfg)
        print('  配置自检: %s' % ('OK' if cok and not hints else (probs + hints)))
    else:
        print('警告: 未给 --target-version，跳过 update_config.txt / instrument_versions.txt')

    print('自检:')
    ok = selfcheck(upd)
    with zipfile.ZipFile(zpath) as z:
        same = (z.read('update.bin') == data) and (z.read('mcuapp.bin') == open(mcu_src, 'rb').read())
        names = sorted(z.namelist())
    print('  自检 zip 内容与磁盘一致: %s (成员 %s)' % ('OK' if same else 'FAIL', names))
    md5_ok = open(mpath).read() == md5
    print('  自检 md5.txt 与 zip 一致: %s' % ('OK' if md5_ok else 'FAIL'))
    if not a.keep_loose:
        os.remove(upd)
        os.remove(mcu_dst)
    return 0 if (ok and same and md5_ok) else 1


if __name__ == '__main__':
    sys.exit(main())
