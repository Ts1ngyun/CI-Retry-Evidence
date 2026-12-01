"""Reconstruct the non-generative decision table of public build 237303."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent
REPORT=ROOT.parent/'cbioportal/consumer-237303.txt'
mods=('native','terminal','marker')

def read_art(entry):
    raw=gzip.decompress((ROOT/entry['file']).read_bytes())
    assert len(raw)==entry['bytes'] and hashlib.sha256(raw).hexdigest()==entry['sha256']
    return raw

def specs(suites):
    todo=[(s,(),s['file']) for s in suites]
    while todo:
        suite, anc, suite_file=todo.pop()
        for s in suite.get('specs',[]):
            yield s,(s['tests'][0]['projectName'],suite_file,' › '.join((*anc,s['title'])))
        todo.extend((s,(*anc,s['title']),suite_file) for s in suite.get('suites',[]))

def profiles():
    manifest=json.loads((ROOT/'manifest.json').read_text())
    windows={m:[] for m in mods}
    exact={}
    input_counts=Counter()
    for row in manifest:
        artifacts=row['reports']
        if not artifacts: continue
        assert set(artifacts)=={'test-results/results.json','test-results/junit.xml'}
        jr=json.loads(read_art(artifacts['test-results/results.json']))
        xr=ET.fromstring(read_art(artifacts['test-results/junit.xml']))
        lookup={}
        for suite in xr.findall('testsuite'):
            for case in suite.findall('testcase'):
                k=suite.get('hostname'),case.get('classname'),case.get('name')
                assert k not in lookup
                lookup[k]=case
        variants={m:{} for m in mods}
        allspecs=list(specs(jr['suites']));assert len(allspecs)==len(lookup)
        assert len({k for _,k in allspecs})==len(allspecs)
        for sp,k in allspecs:
            assert len(sp['tests'])==1
            t=sp['tests'][0];node=lookup[k]
            identity=sp['id']
            # Check that a composite key reconstructible from XML induces the same grouping.
            assert exact.setdefault(k,identity)==identity
            attrs=dict(file=sp['file'],line=sp['line'],title=sp['title'])
            variants['native'][identity]=dict(**attrs,raw={'expectedStatus':t.get('expectedStatus'),'status':t['status']})
            terminal=('failed' if node.find('failure') is not None or node.find('error') is not None
                      else 'skipped' if node.find('skipped') is not None else 'passed')
            marker='[[ATTACHMENT|' in '\n'.join(c.text or '' for c in node.findall('system-out'))
            corrected='flaky' if terminal=='passed' and marker else terminal
            variants['terminal'][identity]=dict(**attrs,status=terminal)
            variants['marker'][identity]=dict(**attrs,status=corrected)
            input_counts[(t['status'],terminal,corrected)]+=1
        for m in mods:
            windows[m].append(dict(pipelineNumber=row['pipeline'],startedAt=row['started'],tests=variants[m]))
    assert len(set(exact.values()))==len(exact)
    return windows,input_counts

def run():
    windows,counts=profiles()
    result={}
    for m,w in windows.items():
        proc=subprocess.run(['node',str(ROOT/'original-kernel.cjs')],input=json.dumps(w),capture_output=True,text=True,check=True)
        result[m]=json.loads(proc.stdout)
    text=REPORT.read_text()
    table=re.findall(r'^\| (.+?) \| `(.+?):(\d+)` \| (\d+) \| (\d+) \|$',text,re.M)
    public=[(title,file,int(line),int(p),int(f)) for title,file,line,p,f in table]
    def tbl(records): return [(r['title'],r['file'],r['line'],r['pass'],r['fail']) for r in records]
    assert tbl(result['native'])==public,(tbl(result['native']),public)
    sections=re.split(r'^## ',text,flags=re.M)[1:]
    assert len(sections)==len(result['native'])
    for section,actual in zip(sections,result['native']):
        assert section.splitlines()[0]==actual['title']
        history=re.findall(r'^\| \d+ \| #(\d+) \| .*? \| .*? \| (\w+) \|$',section,re.M)
        assert [(int(p),s) for p,s in history]==[tuple(r) for r in actual['history']]
    return dict(input_pipelines=[r['pipelineNumber'] for r in windows['native']],
                input_count={','.join(k):v for k,v in sorted(counts.items())},published_matched=True,
                variants=result)
if __name__=='__main__': print(json.dumps(run(),indent=2))
