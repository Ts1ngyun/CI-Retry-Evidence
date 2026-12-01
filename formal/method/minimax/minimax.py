"""Sharp conditional minimax radius for nested counts and equal-cardinality schedules."""
import argparse
import csv
import itertools
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
import duckdb

ROOT=Path(__file__).resolve().parent
DATA=ROOT.parents[1]/"data-study"
WINDOWS={
    "teamscale":(DATA/"ledger/cqse-teamscale","2024-02-01"),
    "playwright":(DATA/"ledger/microsoft-playwright","2024-08-01"),
    "teamscale_later":(DATA/"replication/ledger/cqse-teamscale","2024-03-10"),
    "playwright_later":(DATA/"replication/ledger/microsoft-playwright","2024-09-10"),
    "gitlab_projection":(DATA/"replication/ledger/gitlab-org-gitlab","2024-08-01"),
}

def universal(batches, recovered):
    """batches are (number offered, number of eligible terminal passes, selected count)."""
    space=capacity=0
    for n,p,k in batches:
        if not 0<=p<=n or not 0<=k<=n:
            raise ValueError("invalid batch")
        space+=p
        capacity+=min(p,2*min(k,n-k))
    if recovered is None:return capacity
    if not 0<=recovered<=space: raise ValueError("invalid recovery count")
    return min(capacity,2*recovered,2*(space-recovered))


def raw_error(batches, recovered):
    up=sum(min(p,k,n-k) for n,p,k in batches)
    flat=sum(min(p,n-min(k,n-k)) for n,p,k in batches)
    return up if recovered is None else min(recovered,up,up+flat-recovered)


def universal_rows(db,days):
    records=db.execute("""select day,pipeline_id,job_id,env,count(*) n,
         countif(eligible and not last_fail) p,countif(selected_rate) k,
         countif(eligible and any_fail and not last_fail) r
         from source group by all order by day,pipeline_id,job_id,env""").fetchall()
    for level,key_len in (("T",1),("P",1),("J",3),("B",4),("R",4)):
        by_day=defaultdict(lambda:[0]*4)
        for key,rows in itertools.groupby(records,key=lambda row:row[:key_len]):
            batches=[]; recov=0
            for *_,n,p,k,r in rows:
                assert 0<=r<=p and k==(n+3)//4
                batches.append((n,p,k));recov+=r
            r_arg=None if level=="T" else recov
            width=universal(batches,r_arg) if level!="R" else 0
            # Even with identities, the bias of leaving terminal scores uncorrected persists.
            bias=raw_error(batches,r_arg)
            info=by_day[key[0]]
            for i,v in enumerate((sum(b[0] for b in batches),recov,width,bias)):info[i]+=v
        for day in days: by_day[day]
        aggregate=list(map(sum,zip(*by_day.values())))
        for d,(n,r,w,bias) in [*by_day.items(),("all",aggregate)]:
            yield dict(day=d,level=level,offered=n,recovered=r,width=w,radius=w/2,
                       radius_per1000=500*w/n if n else None,below_one_per1000=500*w<n if n else None,
                       max_raw_error=bias,raw_per1000=1000*bias/n if n else None)


def extrema(npos,nneg,free,r):
    if r is None:return -nneg,npos
    zero=free-npos-nneg
    # Bottom/top r weights among the terminal passes known within the count cell.
    return -min(r,nneg)+max(0,r-nneg-zero), min(r,npos)-max(0,r-npos-zero)


def fixed_rows(db,days):
    for a,b in (("rate","last"),("rate","hash"),("last","hash")):
        for level,group in (("T","day"),("P","day"),("J","day,pipeline_id,job_id"),
                            ("B","day,pipeline_id,job_id,env"),("J8","day,pipeline_id,job_id,bucket"),("R","day")):
            data=db.execute(f"""with rows as (select *, selected_{a}::int-selected_{b}::int w,
                      hash(20261130,test,env)%8 bucket from source)
                 select day,count(*),countif(eligible and not last_fail),
                    countif(eligible and not last_fail and w=1),
                    countif(eligible and not last_fail and w=-1),
                    countif(eligible and not last_fail and any_fail),
                    sum(case when eligible and last_fail then w else 0 end),
                    sum(case when eligible and any_fail then w else 0 end)
                 from rows group by {group}""").fetchall()
            by_day=defaultdict(lambda:[0]*5)
            for day,n,p,pos,neg,r,base,obs in data:
                low,high=extrema(pos,neg,p,None if level=="T" else r)
                lo,hi=(obs,obs) if level=="R" else (base+low,base+high)
                assert lo<=obs<=hi
                for i,v in enumerate((n,base,obs,lo,hi)):by_day[day][i]+=v
            for day in days: by_day[day]
            agg=list(map(sum,zip(*by_day.values())))
            for day,(n,base,obs,lo,hi) in [*sorted(by_day.items()),("all",agg)]:
                mid=(lo+hi)/2
                yield dict(day=day,pair=a+"-"+b,level=level,offered=n,terminal=base,observed=obs,
                           lower=lo,upper=hi,width=hi-lo,midpoint=mid,radius=(hi-lo)/2,
                           realized_mid_abs_error=abs(mid-obs),realized_terminal_abs_error=abs(base-obs),
                           radius_per1000=(hi-lo)*500/n if n else None,below_one_per1000=(hi-lo)*500<n if n else None)


def output(path,rows):
    temporary=path.with_suffix(".partial")
    with temporary.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0].keys())
        writer.writeheader();writer.writerows(rows)
    temporary.replace(path)


def run(required):
    all_u=[];all_f=[]
    for window,(folder,s) in WINDOWS.items():
        docs=[folder/((date.fromisoformat(s)+timedelta(days=i)).isoformat()+".parquet") for i in range(10)]
        if not all(p.is_file() for p in docs):
            if window in required:raise RuntimeError(window+" incomplete")
            continue
        db=duckdb.connect()
        db.execute("set threads=2")
        db.read_parquet([str(p) for p in docs[2:]]).create_view("source")
        days=[date.fromisoformat(p.stem) for p in docs[2:]]
        u=[dict(window=window,**v) for v in universal_rows(db,days)]
        f=[dict(window=window,**v) for v in fixed_rows(db,days)]
        widths={(str(v["day"]),v["level"]):v["width"] for v in u}
        for row in f:
            if row["level"]!="J8":assert row["width"]<=widths[str(row["day"]),row["level"]]
        all_u.extend(u); all_f.extend(f)
        db.close()
    output(ROOT/"universal.csv",all_u);output(ROOT/"fixed.csv",all_f)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--require",action="append",choices=WINDOWS,default=[])
    run(parser.parse_args().require)
