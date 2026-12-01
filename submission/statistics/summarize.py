"""Aggregate normalized paired effects and enumerate empirical two-day block resamples."""
import csv
import itertools
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
groups = defaultdict(list)
for r in csv.DictReader((ROOT/'daily.csv').open()):
    groups[tuple(r[k] for k in ('cohort','budget','a','b'))].append(r)
assert len(groups)==45

def effect(rows,target):
    denom=sum(int(r['offered']) for r in rows)
    num=sum(int(r[target]) if target!='change' else int(r['ever'])-int(r['terminal']) for r in rows)
    return 1000*num/denom

out=[]
for key,rows in groups.items():
    assert len(rows)==8
    blocks=[rows[i:i+2] for i in range(0,8,2)]
    record=dict(zip(('cohort','budget','a','b'), key))
    for field in ('offered','terminal','ever','unresolved_a','unresolved_b'):
        record[field]=sum(int(r[field]) for r in rows)
    for target in ('terminal','ever','change'):
        dist=sorted(effect([r for i in sample for r in blocks[i]],target) for sample in itertools.product(range(4),repeat=4))
        leave=[effect(rows[:i]+rows[i+1:],target) for i in range(8)]
        for suffix,value in zip(('per1000','lo','hi','loo_min','loo_max'),(effect(rows,target),dist[math.ceil(.025*256)-1],dist[math.ceil(.975*256)-1],min(leave),max(leave))):
            record[target+'_'+suffix]=round(value,8)
    out.append(record)
with (ROOT/'effects.csv').open('w',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=out[0])
    writer.writeheader()
    writer.writerows(out)
for r in out:
    if r['a']=='rate' and r['b']=='last':
        print(*(r[k] for k in ('cohort','budget','terminal','ever','change_per1000','change_lo','change_hi')))
print('strict window reversals',[(r['cohort'],r['budget'],r['a'],r['b']) for r in out if r['terminal']*r['ever']<0])
