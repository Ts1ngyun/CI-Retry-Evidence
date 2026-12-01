"""Fixed J8 archive, actual per-job-and-environment budgets, exact network widths."""
import argparse
import csv
import itertools
from collections import Counter,defaultdict
from datetime import date,timedelta
import duckdb
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'submission/core'))
from crossed import diameter,capacity_model
from minimax import ROOT,WINDOWS,universal,output

def job(rows):
    sizes=Counter();k=Counter();p={};r=Counter();intersection={}
    for day,pipeline,jid,env,bucket,n,passes,ks,rec in rows:
        i=env;j=bucket
        sizes[i]+=n;k[i]+=ks;p[i,j]=passes;r[j]+=rec;intersection[i,j]=rec
    # p includes zero cells: they constrain no hidden positions and do not establish
    # that a genuine crossing is present in the free-position graph.
    left,right=capacity_model(sizes,k,p,r)
    W=diameter(sizes,k,p,r)
    P=Counter();recovered=Counter()
    for (i,j),cnt in p.items():
        P[i]+=cnt
        recovered[i]+=intersection[i,j]
    batches=[(n,P[i],k[i]) for i,n in sizes.items()]
    wj=universal(batches,sum(r.values()))
    wb=sum(universal([(n,P[i],k[i])],recovered[i]) for i,n in sizes.items())
    refine=sum(min(right[i],sum(2*min(t,p[u,j]-t) for (u,j),t in intersection.items() if u==i))
               for i in sizes)
    assert refine<=W<=wj and refine<=wb<=wj
    assert all(k[i]==(n+3)//4 for i,n in sizes.items())
    crossed_cells=sum(sum(p.get((i,j),0)>0 for i in sizes)>1 for j in r)
    crossing_intersection=any(
        count and sum(p.get((i,jj),0)>0 for jj in r)>1 and sum(p.get((ii,j),0)>0 for ii in sizes)>1
        for (i,j),count in p.items())
    crude=min(sum(left.values()),sum(right.values()),sum(p.values()))
    return dict(offered=sum(sizes.values()),recoveries=sum(r.values()),jobs=1,
                multi_env_jobs=int(len(sizes)>1),cells_spanning_batches=crossed_cells,
                nonstar_jobs=int(crossing_intersection),informative_nonstar_jobs=int(crossing_intersection and sum(r.values())>0),
                strict_network_cuts=int(W<crude),J_width=wj,B_width=wb,J8_width=W,
                common_refinement_width=refine,source_sink_upper=crude)


def run(required):
    output_rows=[]
    for window,(folder,start) in WINDOWS.items():
        days=[date.fromisoformat(start)+timedelta(days=i) for i in range(10)]
        files=[folder/(d.isoformat()+".parquet") for d in days]
        if not all(p.is_file() for p in files):
            if window in required:raise ValueError("window missing: "+window)
            continue
        db=duckdb.connect()
        db.execute("set threads=2")
        records=db.execute("""select day,pipeline_id,job_id,env,hash(20261130,test,env)%8 bucket,
           count(*),countif(eligible and not last_fail),countif(selected_rate),countif(eligible and not last_fail and any_fail)
           from read_parquet(?) group by all order by day,pipeline_id,job_id,env,bucket""",
           [[str(p) for p in files[2:]]]).fetchall()
        by_day=defaultdict(Counter)
        sample=None
        for key,rows in itertools.groupby(records,key=lambda row:row[:3]):
            m=job(rows)
            if sample is None:sample=m
            by_day[key[0]].update(m)
        if sample is None:raise ValueError(window+": no scored jobs")
        for d in days[2:]:
            by_day[d].update({k:0 for k in sample})
        total=Counter()
        for row in by_day.values():total.update(row)
        for d,row in [*sorted(by_day.items()),("all",total)]:
            n=row["offered"];w=row["J8_width"]
            output_rows.append(dict(window=window,day=d,**row,J8_radius=w/2,
                                    per1000=500*w/n if n else None,below_one_per1000=500*w<n if n else None))
        db.close()
    output(ROOT/"crossed.csv",output_rows)
    return output_rows


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--require",action="append",default=[],choices=WINDOWS)
    rows=run(p.parse_args().require)
    for row in rows:
        if row["day"]=="all":print(row)
