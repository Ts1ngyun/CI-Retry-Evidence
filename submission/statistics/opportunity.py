"""Day-specific necessary conditions for opposite policy margins under actual equal budgets."""
import csv
from pathlib import Path
import sys
import duckdb

HERE=Path(__file__).resolve().parent
STUDY=HERE.parents[1]/'formal/data-study'
sys.path.insert(0,str(STUDY))
from run import aggregate

def main():
    conn=duckdb.connect(config={'threads':'2','memory_limit':'2GB'})
    rows=[]
    def assess(window,day):
        n,f,r,max_f,max_r=conn.execute("""
        with batches as (select pipeline_id,job_id,env,count(*) n,countif(eligible and last_fail) f,
                           countif(eligible and any_fail and not last_fail) r
                           from scoring group by all),
             capped as (select *,least((n+3)//4,n-(n+3)//4) c from batches)
        select sum(n),sum(f),sum(r),sum(least(c,f,n-f)),sum(least(c,r,n-r)) from capped""").fetchone()
        margin=(n+999)//1000
        rows.append([window,day,n,margin,f,r,max_f,max_r,int(max_f>=margin and max_r>=2*margin)])
    for w,p in [('initial',STUDY/'ledger'),('replication',STUDY/'replication/ledger')]:
        for directory in sorted(p.iterdir()):
            if not directory.is_dir():continue
            for ledger in sorted(directory.glob('*.parquet'))[2:]:
                conn.read_parquet(str(ledger)).create_view('scoring',replace=True)
                assess(w+'-'+directory.name,ledger.stem)
    frame=HERE.parent/'temporal'
    projects={'late':'cqse-teamscale','ts-gap':'cqse-teamscale','pw-gap':'microsoft-playwright'}
    with (frame/'days.csv').open() as f:
        for row in csv.DictReader(f):
            day=row['day']
            files=sorted((frame/'data/raw'/projects[row['window']]).glob(day+'*.parquet'))
            aggregate(conn,[str(p) for p in files],day)
            conn.sql('select * from candidates').create_view('scoring',replace=True)
            assess(row['window'],day)
            assert rows[-1][2]==int(row['offered']) and rows[-1][5]==int(row['recoveries'])
    assert len(rows)==95
    writer=csv.writer(sys.stdout)
    writer.writerow('window day offered margin terminal_failures recoveries max_terminal_difference max_recovery_difference passes_necessary_conditions'.split())
    writer.writerows(rows)
if __name__=='__main__':main()
