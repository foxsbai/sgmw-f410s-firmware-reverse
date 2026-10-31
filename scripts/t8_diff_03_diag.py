#!/usr/bin/env python3
# T8 diff-03: diagnostics — histograms, diagonal map, matched-byte character.
import collections, math

A = "/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_09/mcuapp.bin"
B = "/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_06/mcuapp.bin"
with open(A,'rb') as f: a=f.read()
with open(B,'rb') as f: b=f.read()
print("sizes A=%d B=%d"%(len(a),len(b)))

def hist(x):
    h=[0]*256
    for c in x: h[c]+=1
    return h
ha,hb=hist(a),hist(b)
def H0(h,n):
    return -sum((c/n)*math.log2(c/n) for c in h if c)
print("H0 A=%.4f B=%.4f"%(H0(ha,len(a)),H0(hb,len(b))))
l1=sum(abs(ha[i]/len(a)-hb[i]/len(b)) for i in range(256))
print("histogram L1 distance = %.4f"%(l1))

# ---- diagonal map: use 8-byte anchors unique in B, unique in A ----
K=8
posB=collections.defaultdict(list)
for j in range(len(b)-K+1):
    posB[b[j:j+K]].append(j)
posA=collections.defaultdict(list)
for i in range(len(a)-K+1):
    posA[a[i:i+K]].append(i)
diag=collections.Counter()
anchor_ok=0
for key,js in posB.items():
    if len(js)!=1: continue
    js_=js[0]
    ais=posA.get(key)
    if not ais: continue
    # count unique anchors in A: if repeated, still spread; weight = 1/len
    for i in ais:
        diag[js_-i]+=1
        anchor_ok+=1
print("unique-in-B 8gram anchors present in A: %d positions, distinct deltas=%d"%(anchor_ok,len(diag)))
print("top 30 deltas by anchor count:")
for d,c in diag.most_common(30):
    print("  delta=%8d (0x%06x) count=%d"%(d,d&0xffffffff,c))
print("total anchors: %d, anchors in top30 deltas: %d (%.1f%%)"%(anchor_ok,sum(c for _,c in diag.most_common(30)),100.0*sum(c for _,c in diag.most_common(30))/max(1,anchor_ok)))

# ---- matched bytes character: use tsv from diff-02 ----
rows=[l.split('\t') for l in open("/Users/sakura/个人文件/车机项目/car-reverse/docs/analysis/logs/T8-diff-02-matches.tsv").read().splitlines()[1:]]
mat=bytearray(len(a));
for r in rows:
    i,l=int(r[0]),int(r[2])
    for p in range(i,i+l):
        if p<len(mat): mat[p]=1
def stats(sel):
    n=len(sel)
    if n==0: return "n=0"
    h=[0]*256
    for p in sel: h[a[p]]+=1
    hh=H0(h,n)
    b5=sum(1 for p in sel if a[p]==0xb5)
    p70_47=0
    b05=sum(1 for p in sel if a[p]<=0x05)
    pr=sum(1 for p in sel if 32<=a[p]<127)
    return "n=%6d H0=%.3f b5=%.3f%% le05=%.1f%% printable=%.2f"%(n,hh,100.0*b5/n,100.0*b05/n,pr/n)
sel_m=[p for p in range(len(a)) if mat[p]]
sel_u=[p for p in range(len(a)) if not mat[p]]
print("MATCHED   :",stats(sel_m))
print("UNMATCHED :",stats(sel_u))
for (s,e,name) in [(0,0x2a0,'hdr'),(0x2a0,0x30000,'code'),(0x30000,0x307d8,'data1'),(0x307f8,len(a),'tail')]:
    sm=[p for p in range(s,e) if mat[p]]
    su=[p for p in range(s,e) if not mat[p]]
    print("%s matched  : %s"%(name,stats(sm)))
    print("%s unmatched: %s"%(name,stats(su)))

# ---- contiguity of delta: for matched region, delta per position ----
# build delta map at byte resolution from matches
dmap=[None]*len(a)
for r in rows:
    i,j,l=int(r[0]),int(r[1]),int(r[2])
    for p in range(i,min(i+l,len(a))): dmap[p]=j-i
# summarize runs of constant delta
runs=[]
p=0
while p<len(a):
    if dmap[p] is None: p+=1; continue
    d=dmap[p]; q=p
    while q<len(a) and dmap[q]==d: q+=1
    runs.append((p,d,q-p)); p=q
runs.sort(key=lambda t:-t[2])
print("constant-delta runs (top 25):")
for (s,d,l) in runs[:25]:
    print("  A=0x%06x len=%6d delta=%8d -> B=0x%06x"%(s,l,d,(s+d)&0xffffffff))
print("num constant-delta runs=%d, longest=%d"%(len(runs),runs[0][2] if runs else 0))

# ---- distinct 8-gram intersection (clean statistic) ----
setA=set(a[i:i+8] for i in range(0,len(a)-K+1,1))
setB=set(b[j:j+K] for j in range(0,len(b)-K+1,1))
inter=setA & setB
print("distinct 8-grams A=%d B=%d common=%d (%.1f%% of A)"%(len(setA),len(setB),len(inter),100.0*len(inter)/len(setA)))
# null: compare A to a shuffled copy of B
import random
random.seed(1)
bl=list(b); random.shuffle(bl); bs=bytes(bl)
setS=set(bs[j:j+K] for j in range(0,len(bs)-K+1,1))
print("distinct 8-grams vs shuffled B: common=%d"%len(setA&setS))
