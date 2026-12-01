"""Finite conditional answer dictionaries for a fixed CI query workload."""
from collections import Counter
from pathlib import Path
from math import comb
import json
import sys

HERE = Path(__file__).resolve().parent
BUDGETS = (10, 25, 50)

def answers(groups, r, dimension):
    """Sum distinct row signatures with bounded multiplicities at exactly r rows."""
    zero = (0,) * dimension
    if not 0 <= r <= sum(groups.values()):
        raise ValueError('invalid recovery count')
    if r > 4:
        raise ValueError('research enumerator supports at most four recoveries per job')
    levels = [{zero}] + [set() for _ in range(r)]
    for signature, count in groups.items():
        if len(signature) != dimension or count < 1:
            raise ValueError('invalid signature or multiplicity')
        for used in range(r-1, -1, -1):
            for extra in range(1, min(count, r-used)+1):
                target = levels[used+extra]
                for row in levels[used]:
                    target.add(tuple(x+extra*y for x,y in zip(row, signature)))
                if len(target)>200000:
                    raise ValueError('enumeration state limit exceeded')
    return sorted(levels[r])

def contrast(signature, budget):
    a,b=signature[2*budget:2*budget+2]
    return (a-b,a,b)  # rate-recent, rate-hash, recent-hash

def bits(states):
    return (states-1).bit_length()

def classify(lo,hi):
    return 'positive' if lo>0 else 'negative' if hi<0 else 'tie' if lo==hi==0 else 'undetermined'

def analyze(jobs):
    costs=Counter()
    grids={}
    details=[]
    for job in jobs:
        groups={tuple(v):n for v,n in job['groups']}
        r=job['r']
        space=answers(groups,r,6)
        truth=tuple(job['answer'])
        ordinal=space.index(truth)
        sizes=dict(joint=bits(len(space)),identity=bits(comb(sum(groups.values()),r)),
                   coordinate=sum(bits(len({v[i] for v in space})) for i in range(6)))
        costs.update(sizes)
        details.append(dict(job=job['job'],worlds=comb(sum(groups.values()),r),states=len(space),
                            answer_index=ordinal,**sizes))
        for b,budget in enumerate(BUDGETS):
            keep=lambda v:v[:2*b]+v[2*b+2:]
            compatible=[v for v in space if keep(v)==keep(truth)]
            for i,pair in enumerate(('rate-recent','rate-hash','recent-hash')):
                key=f'{budget}/{pair}'
                agg=grids.setdefault(key,[0]*6)
                fixed=contrast(job['fixed'],b)[i]
                all_values=[contrast(v,b)[i]+fixed for v in space]
                conditional=[contrast(v,b)[i]+fixed for v in compatible]
                for j,val in enumerate((min(all_values),max(all_values),min(conditional),max(conditional),
                                        contrast(truth,b)[i]+fixed,int(len(set(conditional))==1))):
                    agg[j]+=val
    table=[]
    for key,(low,high,lo,hi,d,exact_jobs) in grids.items():
        assert low<=lo<=d<=hi<=high
        table.append(dict(query=key,count_only=[low,high],two_budgets=[lo,hi],truth=d,exact_jobs=exact_jobs,
                          sign=classify(lo,hi)))
    return dict(bits_per_job_summed=costs,details=details,held_out=table)

if __name__=='__main__':
    print(json.dumps(analyze(json.loads((HERE/'histograms.json').read_text())),indent=2))
