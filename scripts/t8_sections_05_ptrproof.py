#!/usr/bin/env python3
# T8 #sections / 05: decisive pointer tests
import struct, collections
P="/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_09/mcuapp.bin"
d=open(P,'rb').read(); N=len(d)
def u16(o): return struct.unpack_from('<H',d,o)[0]
def u32(o): return struct.unpack_from('<I',d,o)[0]
def cls(v):
    if 0x1000<=v<0x40000: return 'F'
    if 0x10000000<=v<0x10010000: return 'R1'
    if 0x10500000<=v<0x10510000: return 'R5'
    if 0x20000000<=v<0x20010000: return 'S2'
    return '-'
def isaddr(v): return cls(v)!='-'

print("[A] 16-bit word histogram split by position mod 4  (pointer high-halves live at off%4==2)")
for off in (0,2):
    h=collections.Counter(u16(o) for o in range(off,N-1,4))
    n=sum(h.values())
    print(f"  off%4=={off} n={n}")
    for v,c in h.most_common(14):
        print(f"    0x{v:04X} {c:6d} {100.0*c/n:5.2f}%")

print("\n[B] high-halfword distribution of ALIGNED 32-bit dwords (off%4==0, high half at +2)")
h=collections.Counter(u32(o)>>16 for o in range(0,N-3,4))
n=sum(h.values())
for v,c in h.most_common(14):
    print(f"    0x{v:04X} {c:6d} {100.0*c/n:5.2f}%")

print("\n[C] target alignment: for FLASH-class and RAM-class dwords, target&3")
for tgt in ('F','R1','R5'):
    mod=collections.Counter()
    tot=0
    for o in range(0,N-3,4):
        v=u32(o)
        if cls(v)==tgt: mod[v&3]+=1; tot+=1
    print(f"  {tgt}: n={tot} mod4 counts (0,1,2,3)={[mod[i] for i in range(4)]}  %0={(100.0*mod[0]/tot):.1f} %2={(100.0*mod[2]/tot):.1f}")

print("\n[D] same test on a NULL (16-bit words of this file shuffled, 1 trial) - control")
import random; random.seed(7)
w=[u16(o) for o in range(0,N-1,2)]; random.shuffle(w)
for tgt in ('F','R1','R5'):
    mod=collections.Counter(); tot=0
    for i in range(0,len(w)-1,2):
        v=w[i]|(w[i+1]<<16)
        if cls(v)==tgt: mod[v&3]+=1; tot+=1
    print(f"  {tgt}: n={tot} mod4={[mod[i] for i in range(4)]}")

print("\n[E] first 0x210 bytes as 16-bit words (both files)")
d6=open("/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_06/mcuapp.bin",'rb').read()
for o in range(0,0x210,16):
    a=" ".join(f"{u16(o+i):04X}" for i in range(0,16,2))
    b=" ".join(f"{struct.unpack_from('<H',d6,o+i)[0]:04X}" for i in range(0,16,2))
    print(f"  0x{o:03X} 09: {a}   06: {b}")

print("\n[F] 'pointer table' test: within the 121-run at 0xABF0, high-halves & low-halves")
run=[]
for o in range(0xABF0,0xABF0+121*4,4):
    run.append(u32(o))
print("  first 40 values:")
for i in range(0,40,4):
    print("   "+" ".join(f"{v:08X}" for v in run[i:i+4]))
print("  low halves unique:",len(set(v&0xFFFF for v in run)),"/",len(run))
print("  high halves:",collections.Counter(f"{v>>16:04X}" for v in run).most_common(10))
print("  sorted? ",sum(1 for i in range(len(run)-1) if run[i+1]>run[i]),"of",len(run)-1,"ascending steps")

print("\n[G] check 0x3E8 table: is it sorted / pairs?")
vals=[u32(o) for o in range(0x3E8,0x440,4)]
print("  vals:", " ".join(f"{v:06X}" for v in vals))
print("  ascending steps:",sum(1 for i in range(len(vals)-1) if vals[i+1]>vals[i]))
