"""Verify native report pairs and evaluate predeclared report-only evidence."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import csv
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / 'cache'
FAIL = {'failed','timedOut'}
BINARY = FAIL | {'passed'}


def read_csv(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def write_csv(name, records):
    if not records:
        raise ValueError(f'no rows for {name}')
    with (ROOT/name).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)


def load_checked(name):
    data=(CACHE/name).read_bytes()
    if hashlib.sha256(data).hexdigest()!=(CACHE/(name+'.sha256')).read_text().strip():
        raise ValueError('source checksum mismatch')
    return data


def json_tests(suite, parents=()):
    for spec in suite.get('specs',[]):
        for test in spec['tests']:
            key=(test['projectName'],spec['file'],' › '.join((*parents,spec['title'])))
            yield key,test
    for child in suite.get('suites',[]):
        yield from json_tests(child,(*parents,child['title']))


def parse_reports(job):
    number=job['job_number']
    raw=load_checked(f'{number}-results.json')
    xml=load_checked(f'{number}-junit.xml')
    report=json.loads(raw)
    left=defaultdict(list)
    right=defaultdict(list)
    for suite in report['suites']:
        for key,test in json_tests(suite):
            left[key].append(test)
    for suite in ET.fromstring(xml).findall('./testsuite'):
        for case in suite.findall('./testcase'):
            right[(suite.attrib.get('hostname',''),case.attrib['classname'],case.attrib['name'])].append(case)
    rows=[]
    for key,tests in sorted(left.items()):
        cases=right.get(key,[])
        matched=len(tests)==len(cases)==1
        for i,test in enumerate(tests):
            chain=test['results']
            statuses=[a['status'] for a in chain]
            terminal=statuses[-1] if chain else ''
            structured=''
            markers=text=False
            extensions=''
            if matched:
                case=cases[0]
                structured=('failed' if any(c.tag in {'failure','error'} for c in case) else
                            'skipped' if case.find('skipped') is not None else 'passed')
                output='\n'.join(c.text or '' for c in case.findall('system-out'))
                markers='[[ATTACHMENT|' in output
                text=bool(output.strip())
                extensions=','.join(c.tag for c in case if c.tag in {'flakyFailure','rerunFailure','flakyError','rerunError'})
            consistent=matched and structured==('failed' if terminal in FAIL else terminal)
            valid_chain=bool(statuses) and all(s in BINARY for s in statuses) and [r['retry'] for r in chain]==list(range(len(chain)))
            eligible=consistent and valid_chain and test.get('expectedStatus')=='passed'
            rows.append(dict(day=job['day'],job=number,project=key[0],file=key[1],title=key[2],ordinal=i,
                             matched=matched,consistent=consistent,eligible=eligible,chain=','.join(statuses),
                             upstream=test['status'],expected=test.get('expectedStatus'),xml_state=structured,
                             extensions=extensions,marker=markers,stdout=text,last=terminal in FAIL,
                             ever=any(s in FAIL for s in statuses)))
    stats=dict(day=job['day'],job=number,status=job['job_status'],version=report['config']['version'],
               json_bytes=len(raw),junit_bytes=len(xml),json_cases=len(rows),xml_cases=sum(map(len,right.values())),
               exact_matches=sum(r['matched'] for r in rows),matching_terminal=sum(r['consistent'] for r in rows),
               xml_only=sum(len(v) for k,v in right.items() if k not in left),
               eligible=sum(r['eligible'] for r in rows),upstream_flaky=report['stats']['flaky'])
    return rows,stats


def primary():
    inventory=read_csv(ROOT/'inventory.csv')
    assert len({(r['pipeline_id'],r['job_number']) for r in inventory if r['job_number']})==sum(bool(r['job_number']) for r in inventory)
    complete_day={d:all(r['availability']=='paired' for r in inventory if r['day']==d)
                  for d in {r['day'] for r in inventory}}
    history=defaultdict(list)
    ledger=[]
    jobs=[]
    for job in sorted((r for r in inventory if r['availability']=='paired'),key=lambda r:(r['day'],r['job_number'])):
        rows,stats=parse_reports(job)
        jobs.append(stats)
        midnight=datetime.fromisoformat(job['day']).replace(tzinfo=timezone.utc)
        finished=datetime.fromisoformat(job['stopped']) if job['stopped'] else None
        batches=defaultdict(list)
        for row in rows:
            key=(row['project'],row['file'],row['title'])
            past=[(d,y) for d,t,y in history[key] if t<=midnight and d<job['day']]
            latest=[y for d,y in past if d==max(x[0] for x in past)]
            recent=sum(latest)/len(latest) if latest else 0.5
            rate=(1+sum(y for _,y in past))/(2+len(past))
            tie=hashlib.sha256(json.dumps([20261130,job['pipeline_id'],job['job_number'],*key,row['ordinal']],ensure_ascii=False).encode()).hexdigest()
            row.update(rate=rate,recent=recent,tie=tie,complete_day=complete_day[job['day']])
            batches[row['project']].append(row)
        for batch in batches.values():
            k=math.ceil(len(batch)/4)
            for name in ('rate','recent','hash'):
                ranked=sorted(batch,key=lambda r:(-r.get(name,0),r['tie']))
                for i,row in enumerate(ranked):
                    row['sel_'+name]=int(i<k)
            for row in batch:
                if row['eligible'] and finished is not None:
                    history[row['project'],row['file'],row['title']].append((job['day'],finished,int(row['last'])))
        ledger.extend(rows)
    write_csv('matches.csv',jobs)
    write_csv('case-ledger.csv',ledger)
    daily=[]
    for day in sorted({r['day'] for r in ledger if r['day']>='2026-11-04'}):
        day_rows=[r for r in ledger if r['day']==day]
        for a,b in [('rate','recent'),('rate','hash'),('recent','hash')]:
            result=Counter(dict(n=0,eligible=0,recoveries=0,terminal=0,ever=0,marker=0,stdout=0,lo=0,hi=0,unresolved_neg=0,unresolved_pos=0))
            for r in day_rows:
                w=r['sel_'+a]-r['sel_'+b]
                result['n']+=1
                if not r['eligible']:
                    result['unresolved_neg']+=min(0,w)
                    result['unresolved_pos']+=max(0,w)
                    continue
                t=r['xml_state']=='failed'
                result['eligible']+=1
                result['recoveries']+=r['ever'] and not r['last']
                result['terminal']+=w*t
                result['ever']+=w*r['ever']
                result['marker']+=w*(t or r['marker'])
                result['stdout']+=w*(t or r['stdout'])
                result['lo']+=w*t if t else min(0,w)
                result['hi']+=w*t if t else max(0,w)
            daily.append(dict(day=day,pair=a+'-'+b,complete_day=complete_day[day],**result))
    write_csv('daily.csv',daily)
    stats=[]
    for scope, rows in [('all_paired',ledger),('scored',[r for r in ledger if r['day']>='2026-11-04'])]:
        for rule in ('marker','stdout','extensions'):
            vals=Counter({key:0 for key in ['TP','FP','FN','TN']})
            for r in rows:
                if r['eligible'] and not r['last']:
                    vals[('TP' if r['ever'] else 'FP') if r[rule] else ('FN' if r['ever'] else 'TN')]+=1
            stats.append(dict(scope=scope,rule=rule,**vals))
    write_csv('heuristics.csv',stats)
    summary=[]
    for condition in ['all_paired','all_jobs_paired_on_day']:
        for pair in ['rate-recent','rate-hash','recent-hash']:
            subset=[r for r in daily if r['pair']==pair and (condition=='all_paired' or r['complete_day'])]
            totals={k:sum(r[k] for r in subset) for k in list(daily[0])[3:]}
            summary.append(dict(scope=condition,pair=pair,days=len(subset),**totals))
    write_csv('summary.csv',summary)

if __name__=='__main__':
    primary()
