#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t10_scan.py —— 静态清点 vendor/theme 下的 RRO overlay 包

输出（默认 stdout，建议重定向）：
  - 每个 APK 的包名、overlay targetPackage / priority / isStatic
  - 条目统计、day vs night 差异（按 zip CRC 比对，不解包）
  - 与主 APK 的对应关系
"""
import os, re, sys, zipfile, struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THEME = os.path.join(ROOT, 'extracted/tice/fs/apks/vendor/theme')
APKS = os.path.join(ROOT, 'extracted/tice/fs/apks')


def axml_strings(data):
    """从二进制 AndroidManifest.xml 的字符串池里取出所有字符串。"""
    if len(data) < 8 or struct.unpack_from('<H', data, 0)[0] != 0x0003:
        return []
    pos = 8
    # 找到 RES_STRING_POOL_TYPE (0x0001)
    while pos + 8 <= len(data):
        t, hsz, sz = struct.unpack_from('<HHI', data, pos)
        if sz < 8 or pos + sz > len(data):
            break
        if t == 0x0001:
            return _parse_pool(data, pos, hsz, sz)
        pos += sz
    return []


def _parse_pool(d, base, hsz, size):
    count, stylecount, flags, strstart, stylestart = struct.unpack_from('<IIIII', d, base + 8)
    utf8 = bool(flags & (1 << 8))
    offs = struct.unpack_from('<%dI' % count, d, base + hsz)
    out = []
    for o in offs:
        p = base + strstart + o
        try:
            if utf8:
                # 1~2 字节长度前缀（UTF-8 变长）
                n = d[p]
                p += 1
                if n & 0x80:
                    n = ((n & 0x7F) << 8) | d[p]; p += 1
                nb = d[p]; p += 1
                if nb & 0x80:
                    nb = ((nb & 0x7F) << 8) | d[p]; p += 1
                out.append(d[p:p + nb].decode('utf-8', 'replace'))
            else:
                n = struct.unpack_from('<H', d, p)[0]; p += 2
                if n & 0x8000:
                    n = ((n & 0x7FFF) << 16) | struct.unpack_from('<H', d, p)[0]; p += 2
                out.append(d[p:p + n * 2].decode('utf-16-le', 'replace'))
        except Exception:
            out.append('')
    return out


def split_ns(s):
    return s.split('/', 1)[1] if '/' in s else s


def apk_info(path):
    info = {'path': path, 'name': os.path.basename(path),
            'size': os.path.getsize(path), 'entries': {}, 'strs': []}
    with zipfile.ZipFile(path) as z:
        for zi in z.infolist():
            info['entries'][zi.filename] = (zi.file_size, zi.CRC)
        try:
            info['strs'] = axml_strings(z.read('AndroidManifest.xml'))
        except KeyError:
            pass
    return info


def overlay_attrs(strs):
    """在字符串池里按 'android/targetPackage' 等属性名后面的值取。返回 dict。"""
    res = {}
    keys = {'targetPackage', 'targetName', 'priority', 'isStatic', 'package', 'category', 'label'}
    for i, s in enumerate(strs):
        k = split_ns(s)
        if k in keys and k not in res:
            # 属性值通常在紧随其后的字符串里；这里只做粗粒度记录，细节由 1.1 节另验
            res[k] = strs[i + 1] if i + 1 < len(strs) else ''
    return res


def main():
    if not os.path.isdir(THEME):
        sys.exit('缺少目录: ' + THEME)
    days = {f[:-4].replace('_ThemeDay', ''): os.path.join(THEME, 'day', f)
            for f in sorted(os.listdir(os.path.join(THEME, 'day'))) if f.endswith('.apk')}
    nights = {f[:-4].replace('_ThemeNight', ''): os.path.join(THEME, 'night', f)
              for f in sorted(os.listdir(os.path.join(THEME, 'night'))) if f.endswith('.apk')}

    print('== 包对 ==')
    for k in sorted(set(days) | set(nights)):
        d = days.get(k); n = nights.get(k)
        print(f'{k:26} day={os.path.getsize(d) if d else "-":>10} night={os.path.getsize(n) if n else "-":>10}')

    print('\n== overlay 属性（从 AXML 字符串池推断）==')
    for k in sorted(set(days) | set(nights)):
        for tag, p in (('day', days.get(k)), ('night', nights.get(k))):
            if not p:
                continue
            info = apk_info(p)
            a = overlay_attrs(info['strs'])
            print(f'{k:26} {tag:5} pkg={a.get("package","?"):45} target={a.get("targetPackage","?"):40} '
                  f'prio={a.get("priority","?")} static={a.get("isStatic","?")} entries={len(info["entries"])}')

    print('\n== day vs night 结构差异（zip CRC）==')
    for k in sorted(set(days) & set(nights)):
        di, ni = apk_info(days[k]), apk_info(nights[k])
        de, ne = di['entries'], ni['entries']
        same = sum(1 for f in de if f in ne and de[f][1] == ne[f][1])
        diff = sum(1 for f in de if f in ne and de[f][1] != ne[f][1])
        onlyd = len(set(de) - set(ne)); onlyn = len(set(ne) - set(de))
        print(f'{k:26} 同名同内容={same:4} 同名异内容={diff:4} 仅day={onlyd:3} 仅night={onlyn:3} 条目={len(de)}/{len(ne)}')


if __name__ == '__main__':
    main()
