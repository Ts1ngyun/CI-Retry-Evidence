"""Account for rich-file reads when queries share a cache and when counts need backfilling."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / 'formal/paired-ci'

def cases(suites):
    for suite in suites:
        for spec in suite.get('specs', []):
            yield from spec['tests']
        yield from cases(suite.get('suites', []))

def count_report(raw):
    fail = {'failed', 'timedOut'}
    return sum(t['results'][-1]['status'] not in fail and any(r['status'] in fail for r in t['results'])
               for t in cases(json.loads(raw)['suites']))

def required(cell):
    truth = cell['truth']
    def certified(lo, hi):
        return lo>0 or hi<0 or lo==hi==0
    jobs = cell['jobs']
    needed = {j['id'] for j in jobs if not certified(truth-j['d']+j['lo'],truth-j['d']+j['hi'])}
    lo,hi = [sum(j['d'] if j['id'] in needed else j[slot] for j in jobs) for slot in ('lo','hi')]
    assert certified(lo,hi) and sum(j['bytes'] for j in jobs if j['id'] in needed)==cell['oracle']
    return needed

def main():
    cells = json.loads((HERE/'surface.json').read_bytes())
    packet = (HERE/'counts.json').read_bytes()
    ids = sorted(json.loads(packet))
    raw = {}
    for job in ids:
        path = ROOT/'cache'/(job+'-results.json')
        raw[job] = path.read_bytes()
        assert hashlib.sha256(raw[job]).hexdigest()==Path(str(path)+'.sha256').read_text().strip()
    times = []
    for _ in range(12):
        start = perf_counter_ns()
        measured = json.dumps({j:count_report(raw[j]) for j in ids},separators=(',',':'),sort_keys=True).encode()
        times.append((perf_counter_ns()-start)/1e6)
        assert packet==measured
    with (ROOT/'size.csv').open() as f:
        sizes = {r['job']:{'raw':int(r['json_raw']),'gzip':int(r['json_gzip'])} for r in csv.DictReader(f) if r['job'] in ids}
    rows = []
    for projection in ('terminal','job_counts'):
        sets = [required(cell) for cell in cells if cell['projection']==projection]
        pooled=set.union(*sets)
        for scale in ('raw','gzip'):
            size = lambda group:sum(sizes[i][scale] for i in group)
            rows.append(dict(projection=projection,unit=scale,queries=len(sets),uncached=sum(map(size,sets)),
                             joint_files=len(pooled),joint_bytes=size(pooled),complete_backfill=size(ids)))
    result = dict(count_bytes=len(packet),count_gzip_bytes=len(gzip.compress(packet,mtime=0)),jobs=len(ids),scenarios=rows)
    print(json.dumps(result,indent=2))
    import sys
    print('Warm in-memory JSON decode, count and encoding: median of 11 post-warmup passes (ms)',round(median(times[1:]),3),file=sys.stderr)
if __name__=='__main__':main()
