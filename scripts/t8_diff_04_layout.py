#!/usr/bin/env python3
# T8 diff-04: layout map. For each 64-byte bin of A, majority delta vs B
# (using unique 8-gram anchors). Also multiset comparison and match-grid tests.
import collections

A="/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_09/mcuapp.bin"
B="/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_06/mcuapp.bin"
a=open(A,'rb').read(); b=open(B,'rb').read()
na,nb=len(a),len(b)

# multiset comparison
ca=collections.Counter(a); cb=collections.Counter(b)
print("multiset diff: bytes only in A=%d only in B=%d common-multiset=%d of %d"%(sum((ca-cb).values()),sum((cb-ca).values()),sum((ca&cb).values()),na))

# anchors unique in BOTH files (unambiguous mapping)
K=8
posA=collections.defaultdict(list); posB=collections.defaultdict(list)
for i in range(na-K+1): posA[a[i:i+K]].append(i)
for j in range(nb-K+1): posB[b[j:j+K]].append(j)
pairs=[]
for key,ai in posA.items():
    if len(ai)!=1: continue
    bi=posB.get(key)
    if bi is None or len(bi)!=1: continue
    pairs.append((ai[0],bi[0]))
pairs.sort()
print("unique-in-both 8gram anchor pairs=%d (%.1f%% of A positions)"%(len(pairs),100.0*len(pairs)/na))

# bin by 256B, majority delta
BIN=256
bins=collections.defaultdict(collections.Counter)
for (i,j) in pairs:
    bins[i//BIN][j-i]+=1
rows=[]
for bi in range((na+BIN-1)//BIN):
    c=bins.get(bi)
    if not c: rows.append((bi*BIN,None,0,0)); continue
    d,n=c.most_common(1)[0]
    tot=sum(c.values())
    rows.append((bi*BIN,d,n/tot,tot))
# compress consecutive same-delta bins into segments
segs=[]
cur=None
for (off,d,frac,tot) in rows:
    if d is None:
        if cur: segs.append(cur); cur=None
        continue
    if cur and cur['d']==d:
        cur['end']=off+BIN; cur['bins']+=1
    else:
        if cur: segs.append(cur)
        cur={'start':off,'end':off+BIN,'d':d,'bins':1}
if cur: segs.append(cur)
print("segments (grouped by majority delta, 256B bins): %d"%len(segs))
print("segments with >=4 bins (1KB):")
for s in segs:
    if s['bins']>=4:
        print("  A 0x%06x-0x%06x (%6d B) delta=%8d -> B 0x%06x-0x%06x"%(
            s['start'],s['end'],s['end']-s['start'],s['d'],(s['start']+s['d'])&0xffffffff,(s['end']+s['d'])&0xffffffff))

# How many bytes of A are covered by any anchor (8-gram present uniquely in B)?
covered=bytearray(na)
for (i,j) in pairs:
    for p in range(i,i+K): covered[p]=1
print("bytes covered by unique-in-both anchors: %d (%.1f%%)"%(sum(covered),100.0*sum(covered)/na))
# coverage by region
for (s,e,name) in [(0,0x2a0,'hdr'),(0x2a0,0x30000,'code'),(0x30000,0x307d8,'data1'),(0x307d8,0x307f8,'vec2'),(0x307f8,na,'tail')]:
    tot=e-s
    m=sum(covered[s:e])
    print("  %-6s 0x%06x-0x%06x covered=%6d/%6d (%.1f%%)"%(name,s,e,m,tot,100.0*m/tot))

# grid test: match starts mod G, for G in 16,32,64,128,256,512,1024
print("matched-anchor start alignment mod G (unique pairs):")
for G in (16,32,64,128,256,512,1024):
    ha=collections.Counter(); hb=collections.Counter()
    for (i,j) in pairs:
        ha[i%G]+=1; hb[j%G]+=1
    ma=ha.most_common(1)[0]; mb=hb.most_common(1)[0]
    print("  G=%4d A top rem=%3d (%.1f%%, chance %.2f%%)  B top rem=%3d (%.1f%%, chance %.2f%%)"%(
        G,ma[0],100.0*ma[1]/len(pairs),100.0/G,mb[0],100.0*mb[1]/len(pairs),100.0/G))

# Is mapping bijective/consistent? Check monotone blocks
segs.sort(key=lambda s:s['start'])
inv=[]
for s in segs:
    if s['bins']>=4: inv.append((s['start'],s['d'],s['bins']))
print("invariant segments >=1KB: %d, total bins=%d of %d"%(len(inv),sum(x[2] for x in inv),len(rows)))
