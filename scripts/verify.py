"""Offline checks from published sufficient statistics. Optional raw replay is separate."""
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def read(name):
    return json.loads((ROOT/name).read_bytes())

def table(name):
    with (ROOT/name).open() as f:
        return list(csv.DictReader(f))

def certified(lo,hi):
    return lo>0 or hi<0 or lo==hi==0

def costs():
    study=read('submission/audit-cost/fields.json')
    assert study['jobs']==20 and study['positive']==7
    assert len((ROOT/'submission/audit-cost/counts.json').read_bytes())==221
    groups={}
    for row in study['grid']:
        cells=row['jobs']
        assert len(cells)==20 and len({j['id'] for j in cells})==20
        scores=sum(j['d'] for j in cells)
        budget,pair,field=row['budget'],row['pair'],row['field']
        cert=set()
        for j in cells:
            p,m,q,r=(j[k] for k in ('positive','negative','neutral','recoveries'))
            f=j['fixed']
            if field=='indices':
                lo=hi=j['d']
            elif field=='terminal':
                lo,hi=f-m,f+p
            elif field=='presence':
                if r==0: lo=hi=f
                else: lo,hi=f-m+int(m+q==0),f+p-int(p+q==0)
            else:
                assert field=='count'
                lo=f-min(m,r)+max(0,r-m-q)
                hi=f+min(p,r)-max(0,r-p-q)
            assert (lo,hi)==(j['lo'],j['hi']) and lo<=j['d']<=hi
            if not certified(scores-j['d']+lo,scores-j['d']+hi):
                cert.add(j['id'])
        assert cert==set(row['required'])
        lo,hi=[sum(j['d'] if j['id'] in cert else j[k] for j in cells) for k in ('lo','hi')]
        assert certified(lo,hi)
        assert sum(j['bytes'] for j in cells if j['id'] in cert)==row['oracle']
        groups[budget,pair,field]=row
    savings=[]
    for (b,p,f),row in groups.items():
        if f!='terminal':continue
        cnt=groups[b,p,'count']
        assert cnt['required']==groups[b,p,'presence']['required'] and groups[b,p,'indices']['oracle']==0
        savings.append(100*(1-cnt['oracle']/row['oracle']))
    assert len(savings)==9 and round(min(savings),1)==59.4 and round(max(savings),1)==68.2
    print('36 file-certificate projections; nine presence/count ties with 59.4–68.2% fewer later rich bytes.')

def policies():
    days=table('submission/audit-statistics/prom-audit-c-results.csv')
    assert len(days)==95 and sum(int(d['offered']) for d in days)==20265298
    assert sum(int(d['eligible']) for d in days)==20144055
    for x,y,total in [('terminal','ever',8),('lagterm','lagever',4)]:
        assert sum(int(d[x])*int(d[y])<0 for d in days)==total
    opp=table('submission/statistics/opportunity.csv')
    assert len(opp)==95
    for day in opp:
        m=(int(day['offered'])+999)//1000
        assert m==int(day['margin'])
        assert int(day['max_terminal_difference'])<m or int(day['max_recovery_difference'])<2*m
    native=table('submission/audit-statistics/native-status.csv')
    for month,expected in [('08',(-60,-33)),('09',(-126,-106))]:
        rows=[d for d in native if d['day'][5:7]==month]
        assert tuple(sum(int(d[k]) for d in rows) for k in ('native_terminal','native_ever'))==expected
    print('95 finite project-days; eight harmonized strict reversals, zero eligible opportunities at the original two-sided margin.')

def main():
    if not __debug__:raise SystemExit('Verification requires assertions enabled.')
    os.environ['PYTHONDONTWRITEBYTECODE']='1'
    manifest = read('MANIFEST.json')
    for path,digest in manifest.items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
    for name in ['scripts/check_replay_isolation.py','scripts/check_crossings.py','submission/core/check_inputs.py','submission/core/crossed_reference.py','submission/statistics/verify_effects.py']:
        subprocess.run([sys.executable,str(ROOT/name)],check=True)
    ledger = subprocess.check_output([sys.executable,str(ROOT/'submission/audit-cost/cost-ledger.py'),'ledger'])
    assert json.loads(ledger) == read('submission/audit-cost/cost-ledger.json')
    policies()
    costs()
    print('Public hashes, math checks and aggregate recalculation passed.')

if __name__=='__main__': main()
