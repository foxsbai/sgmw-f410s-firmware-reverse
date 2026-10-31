#!/usr/bin/env python3
# T8 #sections / 03: are the address-like dwords REAL pointers or a skew artifact?
# null model: shuffle the multiset of 16-bit words (preserves byte histogram,
# 16-bit histogram and word count exactly) then re-count address-like dwords.
import struct, collections, math, random
P="/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_09/mcuapp.bin"
data=open(P,'rb').read(); N=len(data); random.seed(1234)
def u32(b,o): return struct.unpack_from('<I',b,o)[0]
def isaddr(v):
    return (0x1000<=v<0x40000) or (0x10000000<=v<0x10010000) or (0x10500000<=v<0x10510000) or (0x20000000<=v<0x20010000)
def cls(v):
    if 0x1000<=v<0x40000: return 'F'
    if 0x10000000<=v<0x10010000: return 'R1'
    if 0x10500000<=v<0x10510000: return 'R5'
    if 0x20000000<=v<0x20010000: return 'S2'
    return '-'

# ---------- 0) even/odd byte statistics ----------
print("[0] even vs odd byte streams")
for name,off in (("even",0),("odd",1)):
    h=collections.Counter(data[off::2])
    n=sum(h.values()); ent=-sum(c/n*math.log2(c/n) for c in h.values())
    top=h.most_common(8)
    print(f"  {name}: n={n} H={ent:.3f} top="+" ".join(f"{b:02X}:{100.0*c/n:.1f}%" for b,c in top))
h=collections.Counter(data)
n=len(data); print(f"  all : H={-sum(c/n*math.log2(c/n) for c in h.values()):.3f}")

# ---------- 1) per-4KB null model ----------
words=[struct.unpack_from('<H',data,o)[0] for o in range(0,N-1,2)]
nw=len(words)
print(f"\n[1] per-4KB observed vs null(shuffled 16-bit words), 3 trials avg")
print("  off      obs  null   obs/null  obs%   null%")
def null_words(trials=3):
    w=words[:]; out=[]
    for t in range(trials):
        random.shuffle(w)
        out.append(w[:])
    return out
nulls=null_words(3)
for base in range(0x2000,0x33400,0x1000):
    wi=base//2; we=wi+2048
    obs=sum(1 for k in range(wi,we-1) if isaddr(words[k]|(words[k+1]<<16)))
    ns=[]
    for w in nulls:
        seg=w[wi:we]
        c=sum(1 for i in range(0,len(seg)-1,2) if isaddr(seg[i]|(seg[i+1]<<16)))
        ns.append(c)
    nl=sum(ns)/len(ns)
    print(f"  0x{base:05X} {obs:5d} {nl:6.1f} {obs/nl if nl else 0:8.2f} {100.0*obs/1024:5.1f}% {100.0*nl/1024:5.1f}%")

# ---------- 2) alignment of targets ----------
print("\n[2] target low bits (real Thumb/data pointers should avoid 0/low uniformity)")
for c in ('F','R1','R5'):
    mod=collections.Counter(); par=collections.Counter()
    tot=0
    for o in range(0,N-3,4):
        v=u32(data,o)
        if cls(v)==c: mod[v&3]+=1; par[v&1]+=1; tot+=1
    print(f"  {c}: n={tot} mod4={[mod[i] for i in range(4)]} even={par[0]} odd={par[1]} ({100.0*par[1]/tot:.1f}% odd)")
print("  null: mod4 should be ~25% each, odd ~50%")

# ---------- 3) delta between consecutive address-like dwords ----------
print("\n[3] delta of consecutive address-like dwords (adjacent 4B slots)")
same_seg=0; tot=0; small=0
last=None
for o in range(0,N-3,4):
    v=u32(data,o)
    if isaddr(v):
        if last is not None and last[0]==o-4:
            d=abs(v-last[1]); tot+=1
            if d<0x1000: small+=1
            if (v>>12)==(last[1]>>12): same_seg+=1
        last=(o,v)
print(f"  adjacent pairs={tot}  |delta|<0x1000: {small} ({100.0*small/tot:.1f}%)  same 4KB page: {same_seg} ({100.0*same_seg/tot:.1f}%)")

# ---------- 4) entropy of the two candidate segmentations ----------
# how much of the address-likeness is concentrated in "table-like" runs?
print("\n[4] address-like dwords split by run length (run = maximal consecutive addr dwords)")
runs=[]
i=0
while i<N-3:
    if isaddr(u32(data,i)):
        j=i
        while j<N-3 and isaddr(u32(data,j)): j+=4
        runs.append((j-i)//4); i=j
    else: i+=4
L=collections.Counter(runs)
tot=sum(runs); n_iso=L[1]
print(f"  total addr dwords={tot} runs={len(runs)} isolated(len1)={n_iso} ({100.0*n_iso/tot:.1f}%)")
print(f"  run length histogram: "+" ".join(f"{k}:{L[k]}" for k in sorted(L)[:12])+(" ..." if len(L)>12 else ""))
print(f"  dwords in runs>=4: {sum(k*v for k,v in L.items() if k>=4)} ({100.0*sum(k*v for k,v in L.items() if k>=4)/tot:.1f}%)")
