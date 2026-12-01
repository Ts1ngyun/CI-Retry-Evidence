"""Brute-force all feasible labels and all valid schedule pairs, independent of flow."""
from collections import Counter
from itertools import combinations,product
import random
from crossed import witness


def reference(batch,cell,k,counts):
    batches=sorted(set(batch))
    cells=sorted(set(cell)-{None})
    schedules=[set(sum(menu,())) for menu in product(*(
        combinations([i for i,b in enumerate(batch) if g==b],k[g]) for g in batches))]
    labels=[set(sum(assign,())) for assign in product(*(
        combinations([i for i,c in enumerate(cell) if j==c],counts[j]) for j in cells))]
    best=0
    for a,b in product(schedules,repeat=2):
        scores=[len(y&a)-len(y&b) for y in labels]
        best=max(best,max(scores)-min(scores))
    return best


def check(batch,cell,k,r):
    width,a,b,y,z,padded=witness(batch,cell,k,r)
    assert all(sum(batch[t]==i for t in a)==sum(batch[t]==i for t in b)==v for i,v in k.items())
    assert all(sum(cell[t]==j for t in y)==sum(cell[t]==j for t in z)==v for j,v in r.items())
    assert all(cell[t] is not None for t in y|z)
    assert width==reference(batch,cell,k,r)
    return padded


if __name__=="__main__":
    for batch,cell in (([0,1],[0]),([0],[0,1])):
        try:
            witness(batch,cell,{0:1},{0:1})
        except ValueError as error:
            assert "same candidate rows" in str(error)
        else:
            raise AssertionError("length mismatch was silently accepted")
    count=padded=0
    # Fixed assignment of 1..4 actual IDs to two schedule batches, exhaust *all*
    # placements among two storage cells / fixed rows and all budgets and counts.
    for n in range(1,5):
        batches=[i%2 for i in range(n)]
        ns=Counter(batches)
        for cells in product((None,0,1),repeat=n):
            ps=Counter(v for v in cells if v is not None)
            for k0 in product(*(range(v+1) for v in ns.values())):
                for r0 in product(*(range(v+1) for v in ps.values())):
                    padded+=bool(check(batches,cells,dict(zip(ns,k0)),dict(zip(ps,r0))))
                    count+=1
    rng=random.Random(70831)
    for _ in range(600):
        n=rng.randint(2,9)
        batches=[rng.randrange(3) for _ in range(n)]
        cells=[rng.choice((None,0,1,2)) for _ in range(n)]
        ns=Counter(batches); ps=Counter(v for v in cells if v is not None)
        k={b:rng.randint(0,n) for b,n in ns.items()}; r={j:rng.randint(0,p) for j,p in ps.items()}
        padded+=bool(check(batches,cells,k,r)); count+=1
    # One cell has an odd maximum flow because only one of its free positions is usable
    # in a non-saturated batch; the saturated batch absorbs the padding.
    test=check([0,1,1],[0,0,None],{0:0,1:1},{0:1})
    assert test>0 and padded>0
    # 25% rounded budgets: source capacity 4, sink capacity 4, internal cut 3.
    batch=[0,0,0,1,1];cells=[1,1,1,0,1]
    k={0:1,1:1};r={0:0,1:2}
    assert reference(batch,cells,k,r)==3
    extra=check(batch,cells,k,r)
    print(f"PASS {count+2} crossed inputs; {padded+1+bool(extra)} needed odd cell-flow completion; checked actual witness assignments.")
