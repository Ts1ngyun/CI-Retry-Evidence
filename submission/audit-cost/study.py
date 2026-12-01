"""File-granularity certification on native CircleCI job pairs; no imputed labor cost."""
import csv,json,itertools
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DATA=ROOT.parents[1]/'formal/paired-ci'
def read(name):
    with (DATA/name).open() as f:return list(csv.DictReader(f))
def evaluate():
    sizes={r['job']:r for r in read('size.csv')}
    jobs=[dict(job=r['job'],lo=int(r['lo']),hi=int(r['hi']),truth=int(r['ever']),cost=int(sizes[r['job']]['json_raw'])) for r in read('xml-independent-replay.csv') if r['day']>='2026-11-04']
    lo=sum(x['lo'] for x in jobs);hi=sum(x['hi'] for x in jobs)
    variable=[x for x in jobs if x['hi']>x['lo']]
    assert all(x['lo']<=x['truth']<=x['hi'] for x in jobs)
    truth=sum(x['truth'] for x in jobs)
    def state(sub):
        return (lo+sum(x['truth']-x['lo'] for x in sub),hi-sum(x['hi']-x['truth'] for x in sub))
    def done(sub):
        a,b=state(sub)
        return a>0 or b<0 or a==b==0
    def result(sub):
        assert done(sub)
        return dict(jobs=len(sub),bytes=sum(x['cost'] for x in sub),interval=state(sub),ids=[x['job'] for x in sub])
    oracle=None
    for count in range(len(variable)+1):
        for sub in itertools.combinations(variable,count):
            cost=sum(x['cost'] for x in sub)
            if (oracle is None or cost<oracle['bytes']) and done(sub):oracle=result(sub)
    def seq(key):
        selected=[]
        for x in sorted(variable,key=key):
            if done(selected):break
            selected.append(x)
        return result(selected)
    return dict(primary='rate minus recent, XML-only histories, observed inventories',cost='uncompressed JSON payload bytes',jobs=len(jobs),variable_jobs=len(variable),truth=truth,original=[lo,hi],all_raw_bytes=sum(x['cost'] for x in jobs),lower_bound_ex_post=oracle,cheapest_first=seq(lambda x:(x['cost'],x['job'])),width_per_byte=seq(lambda x:(-(x['hi']-x['lo'])/x['cost'],x['job'])),chronological=seq(lambda x:x['job']))
if __name__=='__main__':print(json.dumps(evaluate(),indent=2))
