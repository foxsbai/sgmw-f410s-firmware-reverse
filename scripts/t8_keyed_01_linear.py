#!/usr/bin/env python3
"""T8 #keyed step1: 字节级线性地址密钥全穷举.

模型 (i = 相对窗口起点的字节下标; b 扫全部 256 值, 因此绝对相位也被覆盖):
  M1 XOR_ADD : plain[i] = c[i] ^ ((a*i + b) & 0xFF)      <- 任务指定
  M2 XOR_XOR : plain[i] = c[i] ^ ((a*i) & 0xFF) ^ b
  M3 SUB_ADD : plain[i] = (c[i] - ((a*i + b) & 0xFF)) & 0xFF
a=0..255, b=0..255 => 每种模式 65536 个候选 (ADD 模式与 SUB 等价, 已由 b 覆盖).

粗筛: 4096 字节窗口的 b5(LR push 高字节, 位于半字高字节)计数 + bx-lr 近似计数.
精筛: top 候选在整段 0x2A0-0x30000 上算 b5 / 70 47 / BL 对.
参照: extracted/tice/mcu/fsl_app.bin 的明文 Thumb 代码 (0x8000-0x3F000).

用法: python3 -I scripts/t8_keyed_01_linear.py <mcuapp.bin> [ref_fsl_app.bin]
"""
import sys

target = sys.argv[1]
ref_path = sys.argv[2] if len(sys.argv) > 2 else None

f = open(target, 'rb').read()
CODE_LO, CODE_HI = 0x2A0, 0x30000
WIN_OFF, WIN_LEN = 0x8000, 4096
TOP_PER_MODE = 300
FULL_TOP = 40

# ---------- 快速打分 (C 速度) ----------
def fastscore(p):
    ev = p[0::2]
    od = p[1::2]
    b5 = od.count(0xB5)
    lr = ev.count(0x70) + od.count(0x47)
    return b5, lr

# ---------- 精确打分 (半字对齐) ----------
def detailed(p):
    ev = p[0::2]
    od = p[1::2]
    b5 = od.count(0xB5)
    b5any = p.count(0xB5)
    lr = sum(1 for x, y in zip(ev, od) if x == 0x70 and y == 0x47)
    bl = sum(1 for x, y in zip(od, od[1:])
             if 0xF0 <= x <= 0xF7 and 0xF8 <= y <= 0xFF)
    pr = sum(1 for x in p if 32 <= x < 127) / max(len(p), 1)
    return b5, b5any, lr, bl, pr

# ---------- 表 ----------
ADD = [bytes(((x + b) & 0xFF) for x in range(256)) for b in range(256)]
SUB = [bytes(((x - b) & 0xFF) for x in range(256)) for b in range(256)]
XOR = [bytes((x ^ b) for x in range(256)) for b in range(256)]

ramp = [bytes(((a * j) & 0xFF) for j in range(256)) for a in range(256)]

seg = f[WIN_OFF:WIN_OFF + WIN_LEN]
reps = WIN_LEN // 256
ci = int.from_bytes(seg, 'little')
nbytes = WIN_LEN

def xor_int(seg, ks):
    return (int.from_bytes(seg, 'little') ^ int.from_bytes(ks, 'little')).to_bytes(len(seg), 'little')

results = []  # (score, mode, a, b, b5, lr)

for a in range(256):
    base = ramp[a]
    # M1 XOR_ADD: ks = (base + b) mod 256, repeated
    for b in range(256):
        ks = (base.translate(ADD[b])) * reps
        p = xor_int(seg, ks)
        b5, lr = fastscore(p)
        results.append((b5 * 1000 + lr, 'XOR_ADD', a, b, b5, lr))
    # M2 XOR_XOR: ks = base ^ b
    for b in range(256):
        ks = (base.translate(XOR[b])) * reps
        p = xor_int(seg, ks)
        b5, lr = fastscore(p)
        results.append((b5 * 1000 + lr, 'XOR_XOR', a, b, b5, lr))
    # M3 SUB_ADD: D = c - base (per-position), then -b global
    D = bytes((seg[j] - base[j & 255]) & 0xFF for j in range(nbytes))
    for b in range(256):
        p = D.translate(SUB[b])
        b5, lr = fastscore(p)
        results.append((b5 * 1000 + lr, 'SUB_ADD', a, b, b5, lr))

# ---------- 逐模式取 top, 精筛 ----------
print("== calibration ==")
print("target raw  win 0x8000: b5=%d bx=%d" % fastscore(seg))
if ref_path:
    r = open(ref_path, 'rb').read()
    rseg = r[0x10000:0x10000 + WIN_LEN]
    print("ref fsl_app 0x10000 : b5=%d bx=%d" % fastscore(rseg))
    print("ref fsl_app 0x20000 : b5=%d bx=%d" % fastscore(r[0x20000:0x20000 + WIN_LEN]))
print()

for mode in ('XOR_ADD', 'XOR_XOR', 'SUB_ADD'):
    mr = [x for x in results if x[1] == mode]
    mr.sort(reverse=True)
    print("== mode %s: top %d on window ==" % (mode, TOP_PER_MODE))
    print("  rank score  a    b    b5win lrwin")
    for i, x in enumerate(mr[:TOP_PER_MODE]):
        if i < 8:
            print("  %4d %6d %3d %3d   %3d %3d" % (i, x[0], x[2], x[3], x[4], x[5]))
    print("  ... best b5win=%d worst-in-top=%d" % (mr[0][4], mr[TOP_PER_MODE - 1][4]))
    print()

# ---------- 全量验证: 每模式前 FULL_TOP 个 ----------
def full_decrypt(mode, a, b):
    n = CODE_HI - CODE_LO
    base = ramp[a]
    if mode == 'XOR_ADD':
        ks = (base.translate(ADD[b])) * (n // 256 + 1)
        ks = ks[:n]
        return (int.from_bytes(f[CODE_LO:CODE_HI], 'little') ^ int.from_bytes(ks, 'little')).to_bytes(n, 'little')
    if mode == 'XOR_XOR':
        ks = (base.translate(XOR[b])) * (n // 256 + 1)
        ks = ks[:n]
        return (int.from_bytes(f[CODE_LO:CODE_HI], 'little') ^ int.from_bytes(ks, 'little')).to_bytes(n, 'little')
    if mode == 'SUB_ADD':
        D = bytes((f[CODE_LO + j] - base[j & 255]) & 0xFF for j in range(n))
        return D.translate(SUB[b])

def prologue(mode, a, b, off=0x1A5A8):
    # 用同一密钥函数在绝对地址处解密 16 字节
    n = 16
    if mode == 'XOR_ADD':
        ks = bytes(((a * (off + j) + b) & 0xFF) for j in range(n))
        return bytes(f[off + j] ^ ks[j] for j in range(n))
    if mode == 'XOR_XOR':
        ks = bytes((((a * (off + j)) & 0xFF) ^ b) for j in range(n))
        return bytes(f[off + j] ^ ks[j] for j in range(n))
    if mode == 'SUB_ADD':
        return bytes((f[off + j] - ((a * (off + j) + b) & 0xFF)) & 0xFF for j in range(n))

print("== full-region validation (top per mode) ==")
print("cand                          b5   b5any   70 47   BL     prt")
for mode in ('XOR_ADD', 'XOR_XOR', 'SUB_ADD'):
    mr = [x for x in results if x[1] == mode]
    mr.sort(reverse=True)
    seen = set()
    for x in mr[:FULL_TOP]:
        key = (x[2], x[3])
        if key in seen:
            continue
        seen.add(key)
        p = full_decrypt(mode, x[2], x[3])
        b5, b5any, lr, bl, pr = detailed(p)
        ph = prologue(mode, x[2], x[3])
        hw = ' '.join('%04X' % (ph[i] | (ph[i + 1] << 8)) for i in range(0, 16, 2))
        print("%-10s a=%3d b=%3d        %5d %6d %5d %5d  %.3f | %s"
              % (mode, x[2], x[3], b5, b5any, lr, bl, pr, hw))
print()
print("baseline raw region: b5=%d b5any=%d lr=%d bl=%d" % detailed(f[CODE_LO:CODE_HI])[:4])
