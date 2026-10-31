#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
t21_scan_dex.py —— 在全部 APK 的 dex 里搜主题切换相关线索

只扫 classes*.dex（不扫资源），按字节子串计数，输出命中清单。
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APKS = os.path.join(ROOT, 'extracted/tice/fs/apks')

NEEDLES = [
    b'sgmw.settings.ui_mode',
    b'SWMG_SETTINGS_UI_MODE',
    b'settings.ui_mode',
    b'setApplicationEnabledSetting',
    b'setComponentEnabledSetting',
    b'COMPONENT_ENABLED_STATE',
    b'theme_day',
    b'theme_night',
    b'ThemeDay',
    b'ThemeNight',
    b'ThemeStore',
    b'INSTRUMENT_THEME',
    b'ui_mode',
]


def scan(path):
    hits = {}
    try:
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if n.startswith('classes') and n.endswith('.dex'):
                    data = z.read(n)
                    for nd in NEEDLES:
                        c = data.count(nd)
                        if c:
                            hits[nd.decode()] = hits.get(nd.decode(), 0) + c
    except Exception as e:
        return None, str(e)
    return hits, None


def main():
    rows = []
    for base, _, files in os.walk(APKS):
        for f in sorted(files):
            if not f.endswith('.apk'):
                continue
            p = os.path.join(base, f)
            hits, err = scan(p)
            if err:
                print('ERR', f, err)
                continue
            if hits:
                rel = os.path.relpath(p, APKS)
                rows.append((rel, hits))
    for rel, hits in sorted(rows):
        print(f'{rel}: ' + ', '.join(f'{k}={v}' for k, v in sorted(hits.items())))


if __name__ == '__main__':
    main()
