#!/usr/bin/env python3
# T8 #sections / 02: structural probes
import struct, collections, math
B = "/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/"
data = open(B+"v1_09/mcuapp.bin",'rb').read()
d06  = open(B+"v1_06/mcuapp.bin",'rb').read()
N = len(data)
def u32(buf,o): return struct.unpack_from('<I',buf,o)[0]
def u16(buf,o): return struct.unpack_from('<H',buf,o)[0]

def cls(v):
    if 0x1000 <= v < 0x40000: return 'F'
    if 0x10000000 <= v < 0x10010000: return 'R1'
    if 0x10500000 <= v < 0x10510000: return 'R5'
    if 0x20000000 <= v < 0x20010000: return 'S2'
    if v < 0x1000: return 'L'
    return '-'
ADDR = set('FR1R5S2'.replace('R1','R').replace('R5','R').replace('S2','S')) # unused

def isaddr(v): return cls(v) in ('F','R1','R5','S2')

# ---------- A) per-4KB block: addr density, b5 count, printable ----------
print("[A] per-4KB block profile (only 0x200-0x33400)")
print("  off     wordN addrN addr%  b5cnt  print%  runmax")
runmax_global = 0
for base in range(0x2000, 0x33400, 0x1000):
    chunk = data[base:base+0x1000]
    n = len(chunk)//4
    an = sum(1 for i in range(n) if isaddr(u32(chunk,i*4)))
    b5 = chunk.count(0xB5)
    pr = sum(1 for c in chunk if 32<=c<127)
    # longest run of consecutive address dwords
    best=cur=0
    for i in range(n):
        if isaddr(u32(chunk,i*4)): cur+=1; best=max(best,cur)
        else: cur=0
    runmax_global=max(runmax_global,best)
    print(f"  0x{base:05X} {n:5d} {an:5d} {100.0*an/n:5.1f}% {b5:5d} {100.0*pr/len(chunk):6.1f}% {best:5d}")
print(f"  global longest run of consecutive address-like dwords = {runmax_global}")

# ---------- B) top address-dword runs ----------
print("\n[B] top 20 runs of consecutive address-like dwords (len>=4)")
runs=[]
i=0
while i < N-3:
    if isaddr(u32(data,i)):
        j=i
        while j < N-3 and isaddr(u32(data,j)): j+=4
        if (j-i)//4 >= 4: runs.append((i,j,i if False else (j-i)//4))
        i=j
    else: i+=4
runs.sort(key=lambda t:-t[2])
for o,e,l in runs[:20]:
    vals=[u32(data,k) for k in range(o,min(e,o+8*4),4)]
    print(f"  0x{o:05X}-0x{e:05X} len={l:3d} first: "+" ".join(f"{v:08X}" for v in vals))

# ---------- C) 16-bit word histogram ----------
print("\n[C] aligned 16-bit word histogram: top 30 values")
h16 = collections.Counter(u16(data,o) for o in range(0,N-1,2))
tot16 = sum(h16.values())
for v,n in h16.most_common(30):
    print(f"  0x{v:04X} {n:6d} {100.0*n/tot16:5.2f}%")
print("  small 16-bit value counts:")
for v in list(range(0,20))+[0x1000,0x1001,0x2000,0x4000,0x8000]:
    print(f"  0x{v:04X}: {h16.get(v,0)}")

# ---------- D) header region dwords ----------
print("\n[D] header dwords 0x1F0-0x2B0")
for o in range(0x1F0,0x2B0,4):
    v=u32(data,o)
    asc=''.join(chr(c) if 32<=c<127 else '.' for c in data[o:o+4])
    print(f"  0x{o:03X}: {v:08X}  [{cls(v):2s}]  {asc}")

# ---------- E) 0x3E0-0x520 table structure ----------
print("\n[E] 0x3E0-0x520 dword table")
prev=None
for o in range(0x3E0,0x520,4):
    v=u32(data,o)
    d = '' if prev is None else f" d={v-prev:+#x}"
    print(f"  0x{o:04X}: {v:08X}  [{cls(v):2s}]{d}")
    prev=v

# ---------- F) 0x306E0-0x30880 ----------
print("\n[F] 0x306E0-0x30880 : bytes then dwords")
for o in range(0x306E0,0x30700,0x10):
    print(f"  0x{o:05X}: "+" ".join(f"{c:02X}" for c in data[o:o+16]))
for o in range(0x30700,0x30880,4):
    v=u32(data,o)
    print(f"  0x{o:05X}: {v:08X}  [{cls(v):2s}]")

# ---------- G) tail ----------
print("\n[G] last 64 bytes")
for o in range(N-64,N,16):
    print(f"  0x{o:05X}: "+" ".join(f"{c:02X}" for c in data[o:o+16]))

# ---------- H) where are >filesize targets located ----------
print("\n[H] file locations of dwords whose FLASH target >= 0x33380")
cnt=collections.Counter()
for o in range(0,N-3,4):
    v=u32(data,o)
    if cls(v)=='F' and v>=N: cnt[o>>10]+=1
for b in sorted(cnt): print(f"  file 0x{b<<10:05X}: {cnt[b]}")
print("  distinct targets >=0x33380 per 1KB:")
cnt2=collections.Counter()
for o in range(0,N-3,4):
    v=u32(data,o)
    if cls(v)=='F' and v>=N: cnt2[v>>10]+=1
for b in sorted(cnt2): print(f"   target 0x{b<<10:05X}-0x{(b<<10)+0x3FF:05X}: {cnt2[b]}")

# ---------- I) 0x1A5A8 content ----------
print("\n[I] bytes at Reset target 0x1A5A8 and around (file offset = addr)")
for o in range(0x1A5A0,0x1A5C0,16):
    print(f"  0x{o:05X}: "+" ".join(f"{c:02X}" for c in data[o:o+16]))

# ---------- J) v1_06 header compare ----------
print("\n[J] v1_06 vs v1_09: header 0x1F0-0x2A0 equality, vector2 area, size")
print(f"  sizes: v1_09={len(data)} v1_06={len(d06)}")
for o in range(0x1F0,0x2A0,4):
    a=u32(data,o); b=u32(d06,o)
    print(f"  0x{o:03X}: 09={a:08X} 06={b:08X} {'SAME' if a==b else 'DIFF'}")
print("  bytes 0x307D0-0x307E8 v1_06:")
print("   "+" ".join(f"{c:02X}" for c in d06[0x307D0:0x307E8]))
print("  bytes 0x307D0-0x307E8 v1_09:")
print("   "+" ".join(f"{c:02X}" for c in data[0x307D0:0x307E8]))
