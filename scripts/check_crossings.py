"""Independent exact schedule-pair oracle, raw-table checks and input probes."""
import csv
import random
import sys
from collections import Counter
from itertools import combinations, product
from pathlib import Path

root = Path(__file__).resolve().parents[1]
method = root / "formal/method/minimax"
sys.path.insert(0, str(root / "submission/core"))
from crossed import diameter, witness

def masks(groups, counts):
    menus = [
        [sum(1 << ix for ix in chosen) for chosen in combinations(g, count)]
        for g, count in zip(groups, counts)
    ]
    return [sum(x) for x in product(*menus)]

def oracle(batch, cell, k, r):
    a = masks([[i for i,x in enumerate(batch) if x==g] for g in k], k.values())
    z = masks([[i for i,x in enumerate(cell) if x==g] for g in r], r.values())
    # Score each world on every single schedule, then use symmetry (A,B) ↔ (B,A).
    capture = [[bin(u & v).count("1") for v in z] for u in a]
    width = 0
    for scores, other in combinations(capture,2):
        gaps=[x-y for x,y in zip(scores,other)]
        width=max(width,max(gaps)-min(gaps))
    return width

def checked(batch,cell,k,r):
    expected=oracle(batch,cell,k,r)
    value,a,b,y,t,_=witness(batch,cell,k,r)
    assert value==expected==len(a&y)-len(a&t)-len(b&y)+len(b&t)
    for g,j in k.items():
        assert sum(batch[h]==g for h in a)==sum(batch[h]==g for h in b)==j
    for g,j in r.items():
        assert sum(cell[h]==g for h in y)==sum(cell[h]==g for h in t)==j
    assert all(cell[h] is not None for h in y|t)
    return value

rng=random.Random(3012091)
for _ in range(1200):
    n=rng.randrange(0,11)
    batch=[rng.randrange(4) for _ in range(n)]
    cell=[rng.choice([None,0,1,2,3]) for _ in range(n)]
    k={g:rng.randrange(v+1) for g,v in Counter(batch).items()}
    r={g:rng.randrange(v+1) for g,v in Counter(x for x in cell if x is not None).items()}
    checked(batch,cell,k,r)
print("D independent oracle: 1,200 seeded cases, zero discrepancies.")

batch=[0]*4+[1]*3+[2]*2
cell=['X','X','Y','Y','X','Z','Z','Z','Z']
k={0:1,1:1,2:1}; r={'X':1,'Y':1,'Z':1}
print("Connected 9-row Hall bottleneck, component and local-cap bounds 6, exact",checked(batch,cell,k,r))
A,B,z,t={3,4,7},{2,5,8},{3,4,7},{0,2,5}
assert all(sum(batch[h]==g for h in A)==sum(batch[h]==g for h in B)==k[g] for g in k)
assert all(sum(cell[h]==j for h in z)==sum(cell[h]==j for h in t)==r[j] for j in r)
assert len(A&z)-len(B&z)==3 and len(A&t)-len(B&t)==-2
print("Cut s->Z + X->batch1 + batch0->t = 2+1+2. Witness scores +3, -2.")
def read(name):
    with (method/name).open() as f: return list(csv.DictReader(f))
u,f,c=map(read,('universal.csv','fixed.csv','crossed.csv'))
us={(row['window'],row['day'],row['level']):int(row['width']) for row in u}
cs={(row['window'],row['day']):int(row['J8_width']) for row in c}
for row in f:
    key=(row['window'],row['day'])
    bound=cs[key] if row['level']=='J8' else us[(*key,row['level'])]
    low,obs,high,width=map(int,[row[x] for x in ('lower','observed','upper','width')])
    assert low<=obs<=high and high-low==width<=bound
for row in c:
    assert row['source_sink_upper']==row['J8_width'] and int(row['strict_network_cuts'])==0
print("Fixed rows",len(f),"universal rows",len(u),"crossed rows",len(c),"; zero containment or aggregate-baseline discrepancies")
