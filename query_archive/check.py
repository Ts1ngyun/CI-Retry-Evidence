"""Check transfer threshold against all fixed-size subsets on small examples."""
import itertools
import json
import random
from pathlib import Path
from study import analyze, answers
from collections import Counter

def verify():
    rng=random.Random(2901)
    for _ in range(250):
        n=rng.randrange(1,9)
        w=[(rng.randrange(-1,2),rng.randrange(-1,2)) for _ in range(n)]
        v=[rng.randrange(-1,2) for _ in range(n)]
        worlds=[]
        for mask in range(1<<n):
            rows=[i for i in range(n) if mask & (1<<i)]
            worlds.append((mask,len(rows),tuple(sum(w[i][j] for i in rows) for j in range(2)),sum(v[i] for i in rows)))
        d=n+1
        for a,k,s,x in worlds:
            for b,l,t,y in worlds:
                if not a&b and k==l and s==t and x!=y:
                    d=min(d,k)
        for r in range(n+1):
            fibers={}
            for _,k,s,x in worlds:
                if k==r:
                    fibers.setdefault(s,set()).add(x)
            assert any(len(f)>1 for f in fibers.values())==(min(r,n-r)>=d)
            if r<=4:
                assert sorted(fibers)==answers(Counter(w),r,2)
    root=Path(__file__).resolve().parent
    assert analyze(json.loads((root/'histograms.json').read_text()))==json.loads((root/'results.json').read_text())
    alt=json.loads((root/'skip_zero/results.json').read_text())
    assert analyze(json.loads((root/'skip_zero/histograms.json').read_text()))==alt
    assert sum(q['sign']=='negative' for q in alt['held_out'])==3
    from basis import compare
    assert json.loads(json.dumps(compare(json.loads((root/"histograms.json").read_text()))))==json.loads((root/"basis.json").read_text())
    print('250 exhaustive small worlds families and frozen job aggregates verified.')
if __name__=='__main__':verify()
