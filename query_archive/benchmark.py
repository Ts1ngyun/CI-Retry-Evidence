"""Local producer/reader computation after parsing the same authenticated inputs."""
import argparse
from collections import Counter
import hashlib
import json
from math import comb
from pathlib import Path
from statistics import median
import time
import tracemalloc
from extract import extract
from study import answers,bits

def unrank(n,r,rank):
    rows=[]
    for k in range(r,0,-1):
        lo=k-1
        hi=n
        while hi>lo+1:
            mid=(lo+hi)//2
            if comb(mid,k)<=rank:lo=mid
            else:hi=mid
        rank-=comb(lo,k)
        rows.append(lo)
        n=lo
    assert rank==0
    return rows

def codec(rows,indices,mode):
    r=len(indices)
    n=len(rows)
    truth=tuple(sum(rows[i][j] for i in indices) for j in range(6))
    if mode=='identity':
        k=sum(comb(i,j+1) for j,i in enumerate(indices))
        payload=k.to_bytes((bits(comb(n,r))+7)//8,'big')
        recovered=unrank(n,r,int.from_bytes(payload,'big'))
        return tuple(sum(rows[i][j] for i in recovered) for j in range(6))
    if mode=='direct':
        # One-byte ZigZag codes suffice for the observed sparse inputs (r <= 2).
        if r==0:return (0,)*6
        packet=bytes(x*2 if x>=0 else -2*x-1 for x in truth)
        return tuple(x//2 if x%2==0 else -(x//2)-1 for x in packet)
    space=answers(Counter(rows),r,6)
    rank=space.index(truth)
    payload=rank.to_bytes((bits(len(space))+7)//8,'big')
    return answers(Counter(rows),r,6)[int.from_bytes(payload,'big')]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    args=parser.parse_args()
    cases=[]
    facts,sizes=extract(args.root.resolve(),capture=cases)
    out={}
    for mode in ('identity','direct','joint'):
        def run():
            for (rows,indices),fact in zip(cases,facts):
                if codec(rows,indices,mode)!=tuple(fact['answer']):
                    raise ValueError('timed codec returned the wrong contrast')
        run()
        times=[]
        for _ in range(15):
            start=time.process_time_ns()
            run()
            times.append((time.process_time_ns()-start)/1e6)
        tracemalloc.start()
        run()
        _,peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        out[mode]=dict(median_cpu_ms=median(times),peak_python_allocated_bytes=peak)
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
