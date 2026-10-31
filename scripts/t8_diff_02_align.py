#!/usr/bin/env python3
# T8 diff-02: content-level alignment v1_09 (A) vs v1_06 (B), greedy seed-and-extend.
# Seed = 24-byte exact match; extend both directions; greedy left-to-right scan.
# Separates "trivial" (single-byte-valued) matches such as zero runs.
import collections, sys

A = "/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_09/mcuapp.bin"
B = "/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_06/mcuapp.bin"

with open(A,'rb') as f: a = f.read()
with open(B,'rb') as f: b = f.read()
print("A(v1_09)=%d B(v1_06)=%d" % (len(a), len(b)))

K = 24
CAP = 64   # positions kept per seed key
idx = collections.defaultdict(list)
for j in range(len(b)-K+1):
    key = b[j:j+K]
    lst = idx.get(key)
    if lst is None:
        idx[key] = [j]
    elif len(lst) < CAP:
        lst.append(j)

# greedy scan over A
matches = []
i = 0
na = len(a)
usedB = bytearray(len(b))
while i <= na-K:
    js = idx.get(a[i:i+K])
    if not js:
        i += 1
        continue
    best = None
    for j in js:
        if usedB[j]:
            continue
        # extend backwards within unmatched A region
        s = 0
        while i-s > 0 and j-s > 0 and a[i-s-1] == b[j-s-1] and usedB[j-s-1] == 0:
            s += 1
        l = K
        while i+l < na and j+l < len(b) and a[i+l] == b[j+l] and usedB[j+l] == 0:
            l += 1
        total = s + l
        if best is None or total > best[0]:
            best = (total, i-s, j-s, s+l)
    if best is None:
        i += 1
        continue
    total, si, sj, L = best
    matches.append((si, sj, L))
    for p in range(sj, sj+L):
        usedB[p] = 1
    i = si + L
    if L < 8:
        i = si + 1  # avoid zero-length loop

print("greedy matches=%d" % len(matches))
cov = sum(l for (_,_,l) in matches)
print("sum len=%d (%.2f%% of A)" % (cov, 100.0*cov/len(a)))

def trivial(x, i, l):
    return len(set(x[i:i+min(l, 4096)])) <= 1

nontrivial = [m for m in matches if not trivial(a, m[0], m[2])]
triv = [m for m in matches if trivial(a, m[0], m[2])]
print("trivial (constant-byte) matches: %d bytes=%d" % (len(triv), sum(m[2] for m in triv)))
print("non-trivial matches: %d bytes=%d (%.2f%%)" % (len(nontrivial), sum(m[2] for m in nontrivial), 100.0*sum(m[2] for m in nontrivial)/len(a)))

big = [m for m in nontrivial if m[2] >= 32]
big.sort(key=lambda t: -t[2])
print("non-trivial >=32B: %d, bytes=%d" % (len(big), sum(m[2] for m in big)))
print("TOP 40 non-trivial matches (A_off B_off len delta=j-i):")
for (i,j,l) in big[:40]:
    print("  A=0x%06x B=0x%06x len=%5d delta=%7d (0x%x)" % (i,j,l,j-i,(j-i)&0xffffffff))

dc = collections.Counter(j-i for (i,j,l) in big)
print("delta dist (>=32B nontrivial), top 20:", dc.most_common(20))
dc2 = collections.Counter(j-i for (i,j,l) in nontrivial)
print("delta dist (all nontrivial), top 20:", dc2.most_common(20))

ld = collections.Counter()
for (_,_,l) in nontrivial:
    b_ = '>=512' if l>=512 else '128-511' if l>=128 else '64-127' if l>=64 else '32-63' if l>=32 else '16-31' if l>=16 else '8-15' if l>=8 else '<8'
    ld[b_] += 1
print("nontrivial length dist:", dict(ld))
print("max nontrivial length:", max((l for (_,_,l) in nontrivial), default=0))

# region breakdown of nontrivial matched bytes in A
regions = [(0,0x2a0,'hdr/vec'),(0x2a0,0x30000,'code'),(0x30000,0x307d8,'data1'),
           (0x307d8,0x307f8,'vec2'),(0x307f8,0x33380,'tail')]
for (s,e,name) in regions:
    tot = max(0, min(e,na)-s)
    m = 0
    for (i,j,l) in nontrivial:
        lo=max(i,s); hi=min(i+l,e)
        if hi>lo: m+=hi-lo
    if tot: print("region %-9s 0x%06x-0x%06x size=%6d nontriv=%5d (%.2f%%)" % (name,s,e,tot,m,100.0*m/tot))

# cluster big matches by A position
big.sort()
if big:
    runs=[]; cur=list(big[0])
    for (i,j,l) in big[1:]:
        if i <= cur[0]+cur[2]+64:
            cur[2]=max(cur[2], i+l-cur[0])
        else:
            runs.append(tuple(cur)); cur=[i,j,l]
    runs.append(tuple(cur))
    print("clusters (gap<=64B): %d; largest 12:" % len(runs))
    for r in sorted(runs,key=lambda t:-t[2])[:12]:
        print("   A=0x%06x len=%d" % (r[0],r[2]))

# save match list
with open("/Users/sakura/个人文件/车机项目/car-reverse/docs/analysis/logs/T8-diff-02-matches.tsv","w") as f:
    f.write("a_off\tb_off\tlen\tdelta\tnontrivial\n")
    for (i,j,l) in sorted(nontrivial):
        f.write("%d\t%d\t%d\t%d\t1\n" % (i,j,l,j-i))
    for (i,j,l) in sorted(triv):
        f.write("%d\t%d\t%d\t%d\t0\n" % (i,j,l,j-i))
print("wrote matches tsv")
