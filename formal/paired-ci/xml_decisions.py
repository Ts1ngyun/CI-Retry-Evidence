"""XML-only retrospective decisions. All sources needed to form lists are explicit."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(inventory, sources, target):
    with inventory.open() as f:
        jobs=sorted((x for x in csv.DictReader(f) if x['availability']=='paired'),key=lambda x:(x['day'],x['job_number']))
    assert len(jobs)==len({j['job_number'] for j in jobs})
    history=defaultdict(list)
    inputs={inventory.name:digest(inventory.read_bytes())}
    rows=[]
    for job in jobs:
        day=job['day']
        midnight=datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
        finished=datetime.fromisoformat(job['stopped']) if job['stopped'] else None
        path=sources/(job['job_number']+'-junit.xml')
        raw=path.read_bytes()
        inputs[path.name]=digest(raw)
        groups=defaultdict(list)
        seen=set()
        for suite in ET.fromstring(raw).findall('./testsuite'):
            for case in suite.findall('./testcase'):
                key=(suite.attrib['hostname'],case.attrib['classname'],case.attrib['name'])
                if key in seen:
                    raise ValueError('duplicate XML key')
                seen.add(key)
                state=('failed' if any(c.tag in {'failure','error'} for c in case) else
                       'skipped' if case.find('skipped') is not None else 'passed')
                output='\n'.join(c.text or '' for c in case.findall('system-out'))
                prior=[(d,y) for d,t,y in history[key] if t<=midnight and d<day]
                latest=max((d for d,_ in prior),default=None)
                recent=[y for d,y in prior if d==latest]
                tie=digest(json.dumps([20261130,job['pipeline_id'],job['job_number'],*key,0],ensure_ascii=False).encode())
                groups[key[0]].append(dict(day=day,job=job['job_number'],project=key[0],file=key[1],title=key[2],
                    xml=state,marker='[[ATTACHMENT|' in output,rate=(1+sum(y for _,y in prior))/(2+len(prior)),
                    recent=sum(recent)/len(recent) if recent else 0.5,tie=tie))
        for entries in groups.values():
            k=math.ceil(len(entries)/4)
            for policy in ('rate','recent'):
                for i,r in enumerate(sorted(entries,key=lambda item:(-item[policy],item['tie']))):
                    r['select_'+policy]=int(i<k)
            for r in entries:
                w=r['select_rate']-r['select_recent']
                failed=r['xml']=='failed'
                r.update(terminal=w*failed,lo=w if failed else min(w,0),hi=w if failed else max(w,0),
                         guessed=w*(failed or (r['xml']=='passed' and r['marker'])))
                if finished is not None and r['xml']!='skipped':
                    history[r['project'],r['file'],r['title']].append((day,finished,failed))
            rows.extend(entries)
    with target.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader();w.writerows(rows)
    target.with_suffix('.receipt.json').write_text(json.dumps(dict(inputs=inputs,output=digest(target.read_bytes())),indent=2)+'\n')

if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('inventory',type=Path);a.add_argument('xml_directory',type=Path);a.add_argument('output',type=Path)
    args=a.parse_args()
    run(args.inventory,args.xml_directory,args.output)
