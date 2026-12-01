"""Cross-check named recoveries in the pinned production archives."""
import re
import json
import ast
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256

RECOVERY = re.compile(rb'\[WARNING\] ([\w.$]+\.[^\r\n]+)\r?\n(?:[^\n]*\[ERROR\]\s+Run \d+:[^\n]*\n)+[^\n]*\[INFO\]\s+Run (\d+): PASS')
PASS = re.compile(rb'\[INFO\]\s+Run \d+: PASS')
SUMMARY = re.compile(rb'\] Tests run: \d+, Failures: \d+, Errors: \d+, Skipped: \d+, Flakes: (\d+)')
def log_rows(blob):
    return sorted((title.decode(),int(end)-1) for title,end in RECOVERY.findall(blob))

def json_rows(blob):
    return sorted((f"{f['classname']}.{f['test']}",f['failed_attempts']) for f in json.loads(blob)['flakes'])


def compare(work, manifest, snapshots, source):
    # Caller checks the fixed collector digest before extracting four formatting definitions.
    tree = ast.parse(source.read_text())
    names = {'Flake','_ordered','_cell','render_markdown'}
    tree.body = [node for node in tree.body if getattr(node,'name',None) in names]
    assert len(tree.body)==len(names)
    scope = {'dataclass':dataclass,'escape':escape}
    exec(compile(tree,str(source),'exec'),scope)
    render = scope['render_markdown']
    entries = {r['id']:r for r in manifest['archives']}

    def contents(entry, member):
        with ZipFile(work/(entry['id']+'.zip')) as z:
            return z.read(member)

    def timestamp(row):
        return datetime.fromisoformat(row['created'].replace('Z','+00:00'))

    counts = Counter()
    prs, keys = set(), set()
    for identifier in manifest['frame']:
        entry = entries[identifier]
        assert entry['name']=='flakes-java-21'
        siblings = [r for r in entries.values() if r['run']==entry['run']]
        logs = [r for r in siblings if r['name']=='incremental-test-java-21.log']
        timed = sorted((abs((timestamp(r)-timestamp(entry)).total_seconds()),r['id']) for r in logs)
        assert timed and (len(timed)==1 or timed[0][0]<timed[1][0]) and timed[0][0]<=2
        logfile = entries[timed[0][1]]
        log = contents(logfile,'incremental-test.log')
        raw = contents(entry,'flakes.json')
        rows = json_rows(raw)
        data = json.loads(raw)
        assert log_rows(log)==rows
        assert len(rows)==len(PASS.findall(log))==sum(map(int,SUMMARY.findall(log)))==data['total_flakes']
        assert sum(n for _,n in rows)==data['total_retried_attempts']
        keys.update((f['module'],f['classname'],f['test']) for f in data['flakes'])
        comment, = [r for r in siblings if r['name']=='ci-comment']
        md = contents(comment,'incremental-test-comment.md').decode()
        pr = contents(comment,'pr-number').decode().strip()
        prs.add(pr)
        text = render([scope['Flake'](**f) for f in data['flakes']],data['label'])
        assert md.count('<summary>Recovered flaky tests')==bool(rows)
        assert not render([],data['label']) and (not rows or text in md)
        matched = any(sha256(md.strip().encode()).hexdigest()==r['sha256_stripped_utf8'] for r in snapshots[pr])
        counts.update(runs=1,positive=bool(rows),alerts=len(rows),matched=matched,matched_alerts=matched*len(rows),
                      json_zip=entry['bytes'],log_zip=logfile['bytes'])
    assert [len(prs),len(keys)]==[13,12]
    assert counts==dict(runs=19,positive=5,alerts=13,matched=13,matched_alerts=10,json_zip=5422,log_zip=3437788),counts
    print(dict(counts))
