"""Run projection with only XML + metadata in its input directory, then open JSON for validation."""
from collections import defaultdict, Counter
import json
from pathlib import Path
import tempfile
from analyze import ROOT, read_csv, write_csv, load_checked, json_tests, FAIL
from xml_decisions import run

def main():
    snapshot=ROOT/'xml-decisions.csv'
    inventory=ROOT/'inventory.csv'
    with tempfile.TemporaryDirectory() as tmp:
        sources=Path(tmp)
        (sources/'inventory.csv').write_bytes(inventory.read_bytes())
        for job in read_csv(inventory):
            if job['availability']=='paired':
                name=job['job_number']+'-junit.xml'
                (sources/name).write_bytes(load_checked(name))
        run(sources/'inventory.csv',sources,snapshot)
    records=read_csv(snapshot)
    by_job=defaultdict(dict)
    for r in records:
        by_job[r['job']][r['project'],r['file'],r['title']]=r
    out=[]
    for job,entries in by_job.items():
        report=json.loads(load_checked(job+'-results.json'))
        cases=[(key,test) for suite in report['suites'] for key,test in json_tests(suite)]
        assert len(cases)==len(entries)==len({k for k,_ in cases})
        totals=Counter(dict(n=0,terminal=0,estimated=0,ever=0,lo=0,hi=0,entailment_violations=0))
        for key,test in cases:
            r=entries[key]
            failed=any(t['status'] in FAIL for t in test['results'])
            totals.update(dict(n=1,terminal=int(r['terminal']),estimated=int(r['guessed']),
                ever=(int(r['select_rate'])-int(r['select_recent']))*failed,lo=int(r['lo']),hi=int(r['hi']),
                entailment_violations=int(r['xml']=='failed' and not failed)))
        out.append(dict(day=r['day'],job=job,**totals))
    write_csv('xml-independent-replay.csv',out)
    total={k:sum(x[k] for x in out if x['day']>='2026-11-04') for k in totals}
    print(total)
if __name__=='__main__':main()
