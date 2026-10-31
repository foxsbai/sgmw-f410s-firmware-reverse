#!/usr/bin/env python3
"""T8: 把文件渲染成灰度位图，用肉眼判断是否是有结构的数据（图形/字库）还是随机。
用法: python3 scripts/t8_render.py <in> <out.png> <width> [lo] [hi]
"""
import sys
from PIL import Image

def main():
    src, dst, w = sys.argv[1], sys.argv[2], int(sys.argv[3], 0)
    d = open(src, "rb").read()
    lo = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0
    hi = int(sys.argv[5], 0) if len(sys.argv) > 5 else len(d)
    d = d[lo:hi]
    h = (len(d) + w - 1) // w
    img = Image.new("L", (w, h))
    img.putdata(list(d) + [0] * (w * h - len(d)))
    img.save(dst)
    print(f"{dst}: {w}x{h}")

if __name__ == "__main__":
    main()
