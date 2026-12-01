from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
import csv,json,random,sys,os
from pathlib import Path
import duckdb
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/'formal/data-study'))
import download,run
def study():
    inventory=defaultdict(list)
    for line in (ROOT/'author.sha512').read_text().splitlines():
        h,p=line.split(maxsplit=1); path=Path(p)
        if path.parts[:2]==('data','raw'):
            inventory[path.parent.name,path.name[:10]].append((h,p))
    results=[]; days=[]
    for name,pj,start,length in [('late','cqse-teamscale','2024-03-20',60),('ts-gap','cqse-teamscale','2024-02-11',28),('pw-gap','microsoft-playwright','2024-08-11',30)]:
        dates=[]
        for i in range(length):
            d=(date.fromisoformat(start)+timedelta(days=i)).isoformat()
            if not inventory[pj,d]:continue
            dates.append(d)
        if name=='late':
            segments=[]
            for d in dates:
                if not segments or (date.fromisoformat(d)-date.fromisoformat(segments[-1][-1])).days!=1:
                    segments.append([])
                segments[-1].append(d)
            dates=max(segments,key=len)
        assert len(dates)>2
        download.ROOT=ROOT
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(download.fetch,[h+' '+p for d in dates for h,p in inventory[pj,d]]))
        con=duckdb.connect();con.execute("set threads=2")
        con.execute("create temp table histories(env varchar,test varchar,day date,finish timestamp,n integer,f0 integer,f1 integer)")
        sums=[]
        for i,d in enumerate(dates):
            run.aggregate(con,[str(ROOT/p) for _,p in inventory[pj,d]],d)
            dest=ROOT/'scratch.parquet'
            run.schedules(con,d,pj,dest)
            n,r,e,t,lo,hi=con.execute("""select count(*),countif(eligible and any_fail and not last_fail),sum(if(eligible and any_fail,selected_rate::int-selected_last::int,0)),sum(if(eligible and last_fail,selected_rate::int-selected_last::int,0)),sum(if(not eligible,least(0,selected_rate::int-selected_last::int),0)),sum(if(not eligible,greatest(0,selected_rate::int-selected_last::int),0)) from read_parquet(?)""",[str(dest)]).fetchone()
            con.execute("""insert into histories select env,test,?::date,finish,count(*),countif(first_fail),countif(last_fail) from candidates where eligible and finish is not null group by env,test,finish""",[d]); dest.unlink()
            if i>=2:
                sums.append((n,r,e,t,lo,hi));days.append([name,d,n,r,e,t,lo,hi])
        con.close()
        n,r,e,t,lo,hi=map(sum,zip(*sums))
        randomizer=random.Random(20261201)
        draws=[]
        blocks=[j for j in range(len(sums)-6) if (date.fromisoformat(dates[j+8])-date.fromisoformat(dates[j+2])).days==6]
        for _ in range(4000 if len(blocks)>1 else 0):
            sample=[]
            while len(sample)<len(sums):
                j=randomizer.choice(blocks);sample+=sums[j:j+7]
            sample=sample[:len(sums)];draws.append(1000*sum(z[2]-z[3] for z in sample)/sum(z[0] for z in sample))
        draws.sort()
        results.append(dict(name=name,project=pj,first=dates[2],last=dates[-1],scored=len(sums),offered=n,recoveries=r,ever=e,terminal=t,change_per_1000=1000*(e-t)/n,seven_day_blocks=len(blocks),moving_week_percentiles=[draws[99],draws[3899]] if draws else None,strict=sum(z[2]*z[3]<0 for z in sums),material=sum(z[2]*z[3]<0 and min(abs(z[2]),abs(z[3]))*1000>=z[0] for z in sums),uncertain=[e+lo,e+hi]))
        (ROOT/'results.json').write_text(json.dumps(results,indent=2))
        with (ROOT/'days.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow('window day offered recoveries ever terminal unresolved_lo unresolved_hi'.split());w.writerows(days)
if __name__=='__main__':study()
