"""File acquisition for certifying policy contrasts on observed cBioPortal nightly jobs."""
import csv
import itertools
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[1] / 'formal/paired-ci'

def read(name):
    with (DATA/name).open() as src:
        return list(csv.DictReader(src))

def identity(r):
    return tuple(r[k] for k in ('job','project','file','title'))

def bounds(jobs, opened):
    return tuple(sum(j['d'] if j['id'] in opened else j[end] for j in jobs) for end in ('lo','hi'))

def certified(interval):
    lo,hi = interval
    return lo>0 or hi<0 or lo==hi==0

def oracle(jobs):
    truth = sum(j['d'] for j in jobs)
    lo,hi = bounds(jobs,set())
    if certified((lo,hi)):
        return 0
    if truth==0:
        return sum(j['bytes'] for j in jobs if j['lo']!=j['hi'])
    # Coverage of the endpoint towards the strict half-line is additive.
    need = 1-lo if truth>0 else hi+1
    cost = {0:0}
    for j in jobs:
        gain = j['d']-j['lo'] if truth>0 else j['hi']-j['d']
        updated = cost.copy()
        for q,c in cost.items():
            k = min(need,q+gain)
            updated[k] = min(updated.get(k,float('inf')), c+j['bytes'])
        cost = updated
    return cost[need]

def sequential(jobs,key):
    active = [j for j in jobs if j['lo']!=j['hi']]
    opened = set()
    cost = 0
    for j in sorted(active,key=key):
        if certified(bounds(jobs,opened)):
            break
        opened.add(j['id'])
        cost += j['bytes']
    assert certified(bounds(jobs,opened))
    return cost

def main():
    rows = [r for r in read('xml-decisions.csv') if r['day']>='2026-11-04']
    truth = {identity(r):r['ever']=='True' for r in read('case-ledger.csv')}
    sizes = {r['job']:int(r['json_raw']) for r in read('size.csv')}
    groups = defaultdict(list)
    for r in rows:
        groups[r['job'],r['project']].append(r)
    costs = []
    for budget in (10,25,50):
        for group in groups.values():
            k = (len(group)*budget+99)//100
            for policy in ('rate','recent','hash'):
                order = sorted(group,key=lambda r:(0 if policy=='hash' else -float(r[policy]),r['tie']))
                for i,r in enumerate(order):
                    r['sel_'+policy] = int(i<k)
                    if budget==25 and policy!='hash':
                        assert r['sel_'+policy] == int(r['select_'+policy])
        for a,b in itertools.combinations(('rate','recent','hash'),2):
            by_job = defaultdict(list)
            for r in rows:
                by_job[r['job']].append((r['sel_'+a]-r['sel_'+b],r['xml']=='failed',truth[identity(r)]))
            for retained in ('terminal','job_counts'):
                jobs = []
                meta = {}
                for ident,items in by_job.items():
                    assert all(flag for _,terminal,flag in items if terminal)
                    fixed = sum(w for w,terminal,_ in items if terminal)
                    free = sorted(w for w,terminal,_ in items if not terminal)
                    recoveries = sum(flag for _,terminal,flag in items if not terminal)
                    meta[ident] = recoveries
                    if retained=='job_counts':
                        lo = fixed+sum(free[:recoveries])
                        hi = fixed+sum(free[len(free)-recoveries:])
                    else:
                        lo = fixed+sum(min(w,0) for w in free)
                        hi = fixed+sum(max(w,0) for w in free)
                    d = sum(w for w,_,flag in items if flag)
                    assert lo<=d<=hi
                    jobs.append(dict(id=ident,lo=lo,hi=hi,d=d,bytes=sizes[ident]))
                cm = oracle(jobs)
                strategies = {name:sequential(jobs,key) for name,key in {
                    'chronological':lambda j:int(j['id']),
                    'cheapest':lambda j:(j['bytes'],j['id']),
                    'width_per_byte':lambda j:(-(j['hi']-j['lo'])/j['bytes'],j['id'])}.items()}
                assert all(v>=cm for v in strategies.values())
                costs.append(dict(budget=budget,pair=a+'-'+b,projection=retained,start=bounds(jobs,set()),truth=sum(j['d'] for j in jobs),oracle=cm,**strategies,jobs=jobs))
    (HERE/'counts.json').write_bytes(json.dumps(meta,separators=(',',':'),sort_keys=True).encode())
    (HERE/'surface.json').write_text(json.dumps(costs,indent=2)+'\n')
    for item in costs:
        print(*(v for k,v in item.items() if k!='jobs'))

if __name__=='__main__':
    main()
