#!/usr/bin/env python3
"""T8 #keyed 标定: 用 BL 目标可解释性 (而非单纯 b5 计数) 度量"像不像真 Thumb 代码".

为什么换判别器: 常量/线性 XOR 可以把"最高频的那个字节"映射成 0xB5,
使 b5 计数虚高到 9% —— 已在 t8_keyed_01 中观察到大量伪峰.
本脚本测量:
  b5      : 半字高字节 == 0xB5 (push with LR)
  lr      : 半字 == 0x4770 (bx lr)
  blpat   : 相邻半字高字节分别落在 F0-F7 / F8-FF 的 BL 形态对数
  bltgt   : 其中按 Thumb-2 BL 解码后目标落在 [0,0x40000) 或 [0x10000000,0x10010000) 的对数
  bcond   : 条件跳转目标落在镜像内的对数
真代码 bltgt/blpat 应接近 1; 伪密钥 bltgt 接近 0.01.

用法: python3 -I scripts/t8_keyed_00_calib.py <mcuapp.bin> <fsl_app.bin>
"""
import sys

mc = open(sys.argv[1], 'rb').read()
fs = open(sys.argv[2], 'rb').read()

FLASH_HI = 0x40000
RAM_LO, RAM_HI = 0x10000000, 0x10010000


def bl_target(addr, hw1, hw2):
    S = (hw1 >> 10) & 1
    imm10 = hw1 & 0x3FF
    J1 = (hw2 >> 13) & 1
    J2 = (hw2 >> 11) & 1
    imm11 = hw2 & 0x7FF
    I1 = 1 - (J1 ^ S)
    I2 = 1 - (J2 ^ S)
    imm = (S << 24) | (I1 << 23) | (I2 << 22) | (imm10 << 12) | (imm11 << 1)
    if imm & (1 << 24):
        imm -= (1 << 25)
    return addr + 4 + imm


def analyze(d, base, name):
    n = len(d)
    b5 = lr = blpat = bltgt = blzero = bcond = condok = b_uncond = bok = 0
    for i in range(0, n - 1, 2):
        hw = d[i] | (d[i + 1] << 8)
        if 0xB500 <= hw <= 0xB5FF:
            b5 += 1
        if hw == 0x4770:
            lr += 1
        addr = base + i
        # 条件跳转 b<cond>, 0xD000-0xDEFF
        if 0xD000 <= hw <= 0xDEFF:
            off = hw & 0xFF
            if off & 0x80:
                off -= 0x100
            tgt = addr + 4 + off * 2
            if 0 <= tgt < FLASH_HI:
                condok += 1
        # 无条件 b, 0xE000-0xE7FF
        if 0xE000 <= hw <= 0xE7FF:
            off = hw & 0x7FF
            if off & 0x400:
                off -= 0x800
            tgt = addr + 4 + off * 2
            if 0 <= tgt < FLASH_HI:
                bok += 1
        if 0xF000 <= hw <= 0xF7FF and i + 3 < n:
            hw2 = d[i + 2] | (d[i + 3] << 8)
            if 0xF800 <= hw2 <= 0xFFFF:
                blpat += 1
                tgt = bl_target(addr, hw, hw2)
                if 0 <= tgt < FLASH_HI or RAM_LO <= tgt < RAM_HI:
                    bltgt += 1
                elif tgt == 0:
                    blzero += 1
    print("%-38s n=%6d b5=%5d lr=%4d blpat=%4d bltgt=%4d (%.3f) "
          "bcond_ok=%5d b_ok=%5d"
          % (name, n, b5, lr, blpat, bltgt, bltgt / max(blpat, 1), condok, bok))


analyze(fs[0x8000:0x3F000], 0x8000, "fsl_app 0x8000-0x3F000 (plain code)")
analyze(fs[0x20000:0x21000], 0x20000, "fsl_app 0x20000-0x21000")
analyze(fs[0x10000:0x11000], 0x10000, "fsl_app 0x10000-0x11000")
analyze(mc[0x2A0:0x30000], 0x2A0, "mcuapp v1_09 0x2A0-0x30000 (raw)")
analyze(mc[0x8000:0x9000], 0x8000, "mcuapp v1_09 0x8000-0x9000 (raw)")
# 随机置换参照: 把同一段字节做 sha256 流式伪随机置换不现实, 用随机数
import random
random.seed(1)
analyze(bytes(random.randrange(256) for _ in range(0x1000)), 0x8000, "random 4KB")
