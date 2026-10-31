#!/usr/bin/env python3
# T8 #sections / 04: cross-version landmark + shift analysis
import struct, collections
B="/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/"
d9=open(B+"v1_09/mcuapp.bin",'rb').read()
d6=open(B+"v1_06/mcuapp.bin",'rb').read()
def find_all(b,pat):
    out=[];i=0
    while True:
        i=b.find(pat,i)
        if i<0: return out
        out.append(i); i+=1

print("[1] landmark patterns")
pats={
 "SP+Reset pair (00 00 01 10 A8 A5 01 00)": bytes.fromhex("00000110A8A50100"),
 "Reset only (A8 A5 01 00)": bytes.fromhex("A8A50100"),
 "SP only (00 00 01 10)": bytes.fromhex("00000110"),
 "0x10001E0C (0C 1E 00 10)": bytes.fromhex("0C1E0010"),
 "LUT start 08x7 21x9": bytes.fromhex("08080808080808212121212121212121"),
 "App Start Wakeup": b"App Start Wakeup",
 "IO IS LOCK": b"IO IS LOCK",
 "8450555": b"8450555",
 "Z410S": b"Z410S",
}
for name,p in pats.items():
    a9=find_all(d9,p); a6=find_all(d6,p)
    print(f"  {name}: v09 {len(a9)} @ {[hex(x) for x in a9[:8]]}; v06 {len(a6)} @ {[hex(x) for x in a6[:8]]}")

print("\n[2] header/vector dwords at 0 in both")
for o in range(0,0x40,4):
    print(f"  0x{o:03X}: 09={struct.unpack_from('<I',d9,o)[0]:08X} 06={struct.unpack_from('<I',d6,o)[0]:08X}")

print("\n[3] per-4KB same-offset byte-match and shifted match (v09[o] vs v06[o+s])")
# first: per-4KB same offset
print("  off      same%   best_shift(0..0x200) match%")
for base in range(0, 0x33000, 0x1000):
    a=d9[base:base+0x1000]
    b=d6[base:base+0x1000]
    same=sum(1 for x,y in zip(a,b) if x==y)
    print(f"  0x{base:05X} {100.0*same/len(a):6.1f}%", end="")
    # best local shift
    best=(0,0)
    for s in range(-0x200,0x201):
        if base+s<0 or base+s+0x1000>len(d6): continue
        bb=d6[base+s:base+s+0x1000]
        m=sum(1 for x,y in zip(a,bb) if x==y)
        if m>best[1]: best=(s,m)
    print(f"   s={best[0]:+#06x} {100.0*best[1]/len(a):5.1f}%")

print("\n[4] tail region detail: v09 0x306C0-0x30860 vs v06 at same and shifted")
for s in (0, 0x150, -0x150):
    if s==0: seg=d6[0x306C0:0x30860]
    else: seg=d6[0x306C0+s:0x30860+s]
    same=sum(1 for x,y in zip(d9[0x306C0:0x30860],seg) if x==y)
    print(f"  shift {s:+#x}: match {same}/{0x1A0}")
print("  v06 bytes 0x306C0-0x307D8 (dwords):")
for o in range(0x306C0,0x307D8,4):
    v=struct.unpack_from('<I',d6,o)[0]
    print(f"   06:{o:05X}: {v:08X}", end="")
    if (o-0x306C0)%16==12: print()
print()
print("  v09 bytes 0x306C0-0x307D8 (dwords):")
for o in range(0x306C0,0x307D8,4):
    v=struct.unpack_from('<I',d9,o)[0]
    print(f"   09:{o:05X}: {v:08X}", end="")
    if (o-0x306C0)%16==12: print()
print()

print("\n[5] where does the +0x150 shift first appear? (running same-offset match in 256B blocks)")
prev=None
for base in range(0,0x33400,0x100):
    a=d9[base:base+0x100]
    b=d6[base:base+0x100]
    if not b: break
    same=sum(1 for x,y in zip(a,b) if x==y)
    if base%0x400==0:
        print(f"  0x{base:05X}: {100.0*same/len(a):5.1f}%", end="")
    if base%0x1000==0x300: print()
