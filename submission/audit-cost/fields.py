"""Contrast terminal, presence, count and exact-index archives on identical files and policies."""
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET
from surface import DATA, HERE, bounds, oracle, sequential

def records(name):
    with (DATA/name).open() as src:
        return list(csv.DictReader(src))

def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode()

def main():
    truth={(r['job'],r['project'],r['file'],r['title']):r['ever']=='True' for r in records('case-ledger.csv')}
    groups=defaultdict(list)
    for r in records('xml-decisions.csv'):
        if r['day']>='2026-11-04':
            groups[r['job'],r['project']].append(r)
    sizes={r['job']:int(r['json_raw']) for r in records('size.csv')}
    meta={k:{} for k in ('presence','count','indices')}
    base={}
    positions={}
    decoded_flags=set()
    for j in sorted({j for j,_ in groups}):
        data=(DATA/'cache'/(j+'-junit.xml')).read_bytes()
        xml=ET.fromstring(data)
        indices=[]
        n=0
        for suite in xml.findall('./testsuite'):
            for case in suite.findall('./testcase'):
                key=(j,suite.attrib['hostname'],case.attrib['classname'],case.attrib['name'])
                positions[key]=n
                terminal=any(x.tag in ('failure','error') for x in case)
                if truth[key] and not terminal:
                    indices.append(n)
                n+=1
        base[j]=[n,hashlib.sha256(data).hexdigest()]
        for k,v in zip(meta,(int(bool(indices)),len(indices),indices)):
            meta[k][j]=v
    decoded=json.loads(encoded(meta['indices']))
    for key,i in positions.items():
        if i in decoded[key[0]]:
            decoded_flags.add(key)
    assert encoded(meta['count'])==(HERE/'counts.json').read_bytes()
    output=[]
    for budget in (10,25,50):
        for batch in groups.values():
            limit=(budget*len(batch)+99)//100
            for rule in ('rate','recent','hash'):
                for i,r in enumerate(sorted(batch,key=lambda r:(0 if rule=='hash' else -float(r[rule]),r['tie']))):
                    r[rule+'_sel']=int(i<limit)
        for a,b in combinations(('rate','recent','hash'),2):
            by_job=defaultdict(list)
            for (j,_),batch in groups.items():
                for r in batch:
                    key=(j,r['project'],r['file'],r['title'])
                    by_job[j].append((r[a+'_sel']-r[b+'_sel'],r['xml']=='failed',truth[key],key in decoded_flags))
            for field in ('terminal','presence','count','indices'):
                jobs=[]
                for j,obs in by_job.items():
                    fixed=sum(w for w,terminal,_,_ in obs if terminal)
                    free=sorted(w for w,terminal,_,_ in obs if not terminal)
                    d=sum(w for w,_,y,_ in obs if y)
                    r=meta['count'][j]
                    if field=='indices':
                        lo=hi=fixed+sum(w for w,terminal,_,flag in obs if flag and not terminal)
                    elif field=='count' or (field=='presence' and r==0):
                        lo=fixed+sum(free[:r])
                        hi=fixed+sum(free[len(free)-r:])
                    else:
                        lo=fixed+sum(min(x,0) for x in free)
                        hi=fixed+sum(max(x,0) for x in free)
                        if field=='presence' and r>0:
                            lo+=int(min(free)>0)
                            hi-=int(max(free)<0)
                    assert lo<=d<=hi
                    jobs.append(dict(id=j,lo=lo,hi=hi,d=d,bytes=sizes[j],positive=free.count(1),negative=free.count(-1),neutral=free.count(0),recoveries=r,fixed=fixed))
                total=sum(j['d'] for j in jobs)
                necessary=[j for j in jobs if not (total-j['d']+j['lo']>0 or total-j['d']+j['hi']<0 or total-j['d']+j['lo']==total-j['d']+j['hi']==0)]
                minimum=oracle(jobs)
                assert minimum==sum(j['bytes'] for j in necessary)
                assert {j['id'] for j in necessary}=={j['id'] for j in jobs if j['lo']!=j['hi']}
                output.append(dict(budget=budget,pair=a+'-'+b,field=field,interval=bounds(jobs,set()),oracle=minimum,truth=total,
                                   required=[j['id'] for j in necessary],jobs=jobs))
    storage={}
    for field,values in meta.items():
        payload=encoded(values)
        bound=encoded({j:[*base[j],v] for j,v in values.items()})
        storage[field]=dict(raw=len(payload),gzip=len(gzip.compress(payload,mtime=0)),bound_raw=len(bound),bound_gzip=len(gzip.compress(bound,mtime=0)))
    print(json.dumps(dict(jobs=len(base),positive=sum(meta['presence'].values()),metadata_bytes=storage,grid=output),indent=2))
if __name__=='__main__':main()
