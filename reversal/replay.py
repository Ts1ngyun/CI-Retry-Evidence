"""Recompute exact day-specific opportunities from source and candidate ledgers."""
import csv
from pathlib import Path
import sys
import duckdb

HERE=Path(__file__).resolve().parent
if len(sys.argv)!=2:raise SystemExit('usage: python replay.py PRIVATE_OR_REPLAY_ROOT')
ROOT=Path(sys.argv[1]).resolve()
STUDY=ROOT/'formal/data-study'
sys.path.insert(0,str(STUDY))
from run import aggregate

def main():
    conn=duckdb.connect(config={'threads':'2','memory_limit':'2GB'})
    rows=[]
    def assess(window,day):
        for budget in (10,25,50):
            n,f,r,ct,cr,co=conn.execute("""
            with batches as (select pipeline_id,job_id,env,count(*) n,countif(eligible and last_fail) t,
                countif(eligible and any_fail and not last_fail) r from scoring group by all),
            caps as (select *,n-t-r o,(n*?+99)//100 k from batches)
            select sum(n),sum(t),sum(r),sum(least(k,n-k,t,n-t)),sum(least(k,n-k,r,n-r)),
                sum(least(k,n-k,o,n-o)) from caps""",[budget]).fetchone()
            rows.append([window,day,budget,n,f,r,ct,cr,co,min(ct,co,cr//2)])
    for w,p in [('initial',STUDY/'ledger'),('replication',STUDY/'replication/ledger')]:
        for directory in sorted(p.iterdir()):
            if not directory.is_dir():continue
            for ledger in sorted(directory.glob('*.parquet'))[2:]:
                conn.read_parquet(str(ledger)).create_view('scoring',replace=True)
                assess(w+'-'+directory.name,ledger.stem)
    frame=ROOT/'submission/temporal'
    projects={'late':'cqse-teamscale','ts-gap':'cqse-teamscale','pw-gap':'microsoft-playwright'}
    with (frame/'days.csv').open() as f:
        for row in csv.DictReader(f):
            day=row['day']
            files=sorted((frame/'data/raw'/projects[row['window']]).glob(day+'*.parquet'))
            aggregate(conn,[str(p) for p in files],day)
            conn.sql('select * from candidates').create_view('scoring',replace=True)
            assess(row['window'],day)
            assert rows[-1][3]==int(row['offered']) and rows[-1][5]==int(row['recoveries'])
    assert len(rows)==285
    writer=csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow('window day budget offered terminal_failures recoveries capacity_terminal capacity_recovered capacity_other max_two_sided_margin'.split())
    writer.writerows(rows)
if __name__=='__main__':main()
