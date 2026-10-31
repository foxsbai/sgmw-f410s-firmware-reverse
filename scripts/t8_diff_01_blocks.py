#!/usr/bin/env python3
# T8 diff-01: content-level alignment between v1_06 and v1_09 mcuapp.bin
# Finds exact-match blocks (>=8B anchors), links into maximal matches, reports
# total matched bytes, length dist, positions, offset-delta distribution.
import sys, os, struct, collections

A = "/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_09/mcuapp.bin"
B = "/Users/sakura/个人文件/车机项目/car-reverse/extracted/instrument/v1_06/mcuapp.bin"

def read(p):
    with open(p, 'rb') as f:
        return f.read()

a = read(A)
b = read(B)
print("A(v1_09)=%d B(v1_06)=%d" % (len(a), len(b)))

def find_matches(x, y, k):
    """Exact k-byte matches; return list of (i,j) start pairs, one per maximal run."""
    idx = collections.defaultdict(list)
    for j in range(len(y)-k+1):
        idx[y[j:j+k]].append(j)
    # collect all anchor pairs
    pairs = []
    for i in range(len(x)-k+1):
        js = idx.get(x[i:i+k])
        if js:
            for j in js:
                pairs.append((i, j))
    return pairs

for k in (8, 12, 16, 32):
    pairs = find_matches(a, b, k)
    print("K=%d anchor pairs=%d" % (k, len(pairs)))
    if k != 8:
        continue
    # extend each anchor to maximal match, dedupe overlapping
    matches = []
    for (i, j) in pairs:
        # extend backwards
        s = 0
        while i-s > 0 and j-s > 0 and a[i-s-1] == b[j-s-1]:
            s += 1
        l = k
        while i+l < len(a) and j+l < len(b) and a[i+l] == b[j+l]:
            l += 1
        matches.append((i-s, j-s, l+s))
    # dedupe: same (i,j,l) or sub-matches contained
    uniq = sorted(set(matches))
    # merge: keep maximal only
    # sort by i, then by -l
    uniq.sort(key=lambda t: (t[0], -t[2]))
    kept = []
    cov_end = -1
    for (i, j, l) in uniq:
        if i < cov_end and kept:
            # contained in previous? approximate check
            pi, pj, pl = kept[-1]
            if i + l <= pi + pl:
                continue
        kept.append((i, j, l))
        cov_end = max(cov_end, i + l)
    print("K=8 maximal matches=%d" % len(kept))
    # coverage in A
    covA = sum(l for (_, _, l) in kept)
    print("matched bytes (sum of lengths, A side)=%d (=%.2f%%)" % (covA, 100.0*covA/len(a)))

    ldist = collections.Counter()
    for (_, _, l) in kept:
        if l >= 512: ldist['>=512'] += 1
        elif l >= 128: ldist['128-511'] += 1
        elif l >= 64: ldist['64-127'] += 1
        elif l >= 32: ldist['32-63'] += 1
        elif l >= 16: ldist['16-31'] += 1
        elif l >= 8: ldist['8-15'] += 1
        else: ldist['<8'] += 1
    print("length dist:", dict(ldist))

    # total bytes in matches >=32
    big = [m for m in kept if m[2] >= 32]
    print("matches >=32B: %d, bytes=%d" % (len(big), sum(m[2] for m in big)))
    big.sort(key=lambda t: -t[2])
    print("top 40 matches (i_A, j_B, len, delta=j-i):")
    for (i, j, l) in big[:40]:
        print("  A=0x%06x B=0x%06x len=%d delta=%d(0x%x)" % (i, j, l, j-i, (j-i) & 0xffffffff))

    # delta distribution for matches >=32
    dc = collections.Counter(j-i for (i, j, l) in big)
    print("top deltas (>=32B matches):", dc.most_common(15))
    # all deltas
    dc2 = collections.Counter(j-i for (i, j, l) in kept if l >= 8)
    print("top deltas (>=8B matches):", dc2.most_common(15))

    # check contiguity: do big matches form contiguous runs in A?
    # report gaps
    big.sort()
    if big:
        runs = []
        cur = list(big[0])
        for (i, j, l) in big[1:]:
            if i <= cur[0] + cur[2] + 4:
                cur[2] = max(cur[2], i + l - cur[0])
            else:
                runs.append(tuple(cur)); cur = [i, j, l]
        runs.append(tuple(cur))
        print("contiguous clusters in A (gap<=4B): %d" % len(runs))
        print("largest clusters:", sorted(((r[2], hex(r[0])) for r in runs), reverse=True)[:10])

    # matched byte fraction by region of A
    regions = [(0,0x2a0,'hdr/vec'), (0x2a0,0x30000,'code'), (0x30000,0x307d8,'data1'),
               (0x307d8,0x307f8,'vec2'), (0x307f8,len(a),'tail')]
    for (s,e,name) in regions:
        tot = max(0, min(e,len(a))-s)
        if tot == 0: continue
        m = 0
        for (i, j, l) in kept:
            lo = max(i, s); hi = min(i+l, e)
            if hi > lo: m += hi-lo
        print("region %-10s 0x%06x-0x%06x size=%6d matched=%6d (%.1f%%)" % (name, s, e, tot, m, 100.0*m/tot))
