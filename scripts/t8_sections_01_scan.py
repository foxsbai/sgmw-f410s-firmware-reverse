#!/usr/bin/env python3
# T8 #sections / 01: enumerate address-like dwords, build reference histogram
import sys, struct, collections, math

PATH = "/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_09/mcuapp.bin"
data = open(PATH,'rb').read()
N = len(data)
print(f"file size = {N} = 0x{N:X}")

def rd32(o): return struct.unpack_from('<I', data, o)[0]

def cls(v):
    if 0x1000 <= v < 0x40000:      return 'FLASH'      # 0x0000-0x3FFFF 取 >=0x1000
    if 0x10000000 <= v < 0x10010000: return 'RAM1000'   # 0x1000xxxx
    if 0x10500000 <= v < 0x10510000: return 'RAM1050'
    if 0x20000000 <= v < 0x20010000: return 'SRAM2000'
    if 0x00000000 <= v < 0x1000:     return 'LOW'       # 小整数/长度
    return 'OTHER'

# ---------- 1) aligned dword scan ----------
counts = collections.Counter()
hits = []
for o in range(0, N-3, 4):
    v = rd32(o)
    c = cls(v)
    counts[c] += 1
    if c in ('FLASH','RAM1000','RAM1050','SRAM2000'):
        hits.append((o, v, c))
tot = sum(counts.values())
print("\n[1] aligned dword classes (n=%d):" % tot)
for k,v in counts.most_common():
    print(f"  {k:9s} {v:7d}  {100.0*v/tot:6.2f}%")

# also unaligned scan for the +1/+2/+3 offsets (fat pointers may be unaligned? check)
print("\n[1b] same scan at offsets +1,+2,+3 (to gauge alignment):")
for sh in (1,2,3):
    c2 = collections.Counter()
    for o in range(sh, N-3, 4):
        c2[cls(rd32(o))] += 1
    addr = sum(v for k,v in c2.items() if k in ('FLASH','RAM1000','RAM1050','SRAM2000'))
    print(f"  +{sh}: addr-like {addr} / {sum(c2.values())} = {100.0*addr/sum(c2.values()):.2f}%")
addrA = sum(v for k,v in counts.items() if k in ('FLASH','RAM1000','RAM1050','SRAM2000'))
print(f"  +0: addr-like {addrA} / {tot} = {100.0*addrA/tot:.2f}%")

# ---------- 2) FLASH target histogram, 1KB bins ----------
print("\n[2] FLASH-class targets: histogram per 1KB bin (only bins with >=1)")
fb = collections.Counter()
for o,v,c in hits:
    if c=='FLASH': fb[v>>10] += 1
for b in sorted(fb):
    print(f"  0x{b<<10:05X}-0x{(b<<10)+0x3FF:05X}: {fb[b]}")

# ---------- 3) RAM-class target histogram, 256B bins ----------
print("\n[3] RAM1000 targets per 256B bin")
rb = collections.Counter()
for o,v,c in hits:
    if c=='RAM1000': rb[(v-0x10000000)>>8] += 1
for b in sorted(rb):
    print(f"  0x{0x10000000+(b<<8):08X}-0x{0x10000000+(b<<8)+0xFF:08X}: {rb[b]}")

print("\n[3b] RAM1050 targets per 256B bin")
rb2 = collections.Counter()
for o,v,c in hits:
    if c=='RAM1050': rb2[(v-0x10500000)>>8] += 1
for b in sorted(rb2):
    print(f"  0x{0x10500000+(b<<8):08X}-0x{0x10500000+(b<<8)+0xFF:08X}: {rb2[b]}")

# ---------- 4) where do the address-like dwords SIT in the file? ----------
print("\n[4] location (file offset) of address-like dwords, 256B bins with counts")
loc = collections.Counter()
for o,v,c in hits: loc[o>>8] += 1
run=[]
for b in sorted(loc):
    run.append((b,loc[b]))
# compress into ranges of consecutive bins with count>0
i=0
while i < len(run):
    j=i
    while j+1 < len(run) and run[j+1][0]==run[j][0]+1: j+=1
    s,e = run[i][0], run[j][0]
    n = sum(x[1] for x in run[i:j+1])
    # count all dwords in that span
    span = (e-s+1)*64
    print(f"  file 0x{s<<8:05X}-0x{((e<<8)+0xFF):05X}: addr dwords {n:4d} / {span:4d} dwords = {100.0*n/span:5.1f}%")
    i=j+1

# ---------- 5) targets vs file size ----------
inside = [ (o,v,c) for o,v,c in hits if c=='FLASH' and v < N ]
outside= [ (o,v,c) for o,v,c in hits if c=='FLASH' and v >= N ]
print(f"\n[5] FLASH targets inside file [0,0x{N:X}): {len(inside)}; >= file end: {len(outside)}")
if outside:
    ov = sorted(v for o,v,c in outside)
    print(f"    outside range: min 0x{ov[0]:05X} max 0x{ov[-1]:05X}; uniq {len(set(ov))}")
    # are outside targets inside [0x33380,0x40000]?
    print(f"    outside <=0x40000: {sum(1 for v in ov if v<=0x40000)} / {len(ov)}")

# ---------- 6) top referenced exact targets ----------
print("\n[6] top 30 exact FLASH targets")
tf = collections.Counter(v for o,v,c in hits if c=='FLASH')
for v,n in tf.most_common(30):
    print(f"  0x{v:05X} x{n}")

print("\n[6b] top 20 exact RAM targets")
tr = collections.Counter(v for o,v,c in hits if c in ('RAM1000','RAM1050','SRAM2000'))
for v,n in tr.most_common(20):
    print(f"  0x{v:08X} x{n}")
