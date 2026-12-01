import csv,sys,glob,time
from pathlib import Path
import duckdb
out=Path(__file__).resolve().parent
p=out.parent
db=duckdb.connect(config={'threads':'2','memory_limit':'1500MB'})
ex=list(csv.DictReader(open(p/'temporal/days.csv'))); original=list(csv.DictReader(open(p/'clock/daily-comparison.csv')))
ds=p.parent/'formal/data-study'
fp=open(out/'prom-audit-c-continuous.csv','w', buffering=1);writer=csv.writer(fp)
writer.writerow('project date offered eligible terminal ever lagterm lagever mixed_clock null_clock mixed_commit missing_env'.split())
for source in ['cqse-teamscale','microsoft-playwright']:
 name=source
 files=sorted(f for dr in [ds/'data/raw',ds/'replication/data/raw',p/'temporal/data/raw'] for f in (dr/source).glob('*.parquet'))
 dates=sorted({f.name[:10] for f in files}); assert len(dates)==len(files)
 db.execute('create or replace table h(env varchar,test varchar,d date,deadline timestamp,n integer,f integer)')
 for idx,d in enumerate(dates):
  filesd=[str(f) for f in files if f.name[:10]==d]
  db.execute("""create or replace table c as select pipeline_id pi,job_id ji,coalesce(test_case_environment,'<unknown>') env,test_case_name test, count(*)=count(distinct retry_count) and min(retry_count)=0 and max(retry_count)=count(*)-1 and countif(generic_result in ('pass-like','fail-like'))=count(*) and pi is not null and ji is not null and test is not null ok,arg_max(generic_result='fail-like',retry_count) t,bool_or(generic_result='fail-like') e,max(pipeline_created_at+pipeline_duration*interval '1 second') deadline from read_parquet(?) group by 1,2,3,4""",[filesd])
  if idx>=2:
   v=[]
   for lag in [0,1]:
    v.append(db.execute("""with daily as (select env,test,d,sum(f) f,sum(n) n from h where deadline <= ?::date - ?::int group by all), s as (select env,test,(sum(f)+1)/(sum(n)+2) rate,arg_max(f/n,d) as recent from daily group by all), a as (select c.*,hash(20261130,pi,ji,c.env,c.test) k,ceil(count(*) over b / 4.0) budget,row_number() over (b order by coalesce(rate,0.5) desc,k,test) i,row_number() over (b order by coalesce(recent,0.5) desc,k,test) j from c left join s using(env,test) window b as (partition by pi,ji,c.env)), z as (select *,cast(i<=budget as int)-cast(j<=budget as int) w from a) select count(*),countif(ok),sum(if(ok and t,w,0)),sum(if(ok and e,w,0)) from z""",[d,lag]).fetchone())
   chk=db.execute("""with z as (select pipeline_id, count(distinct pipeline_created_at+pipeline_duration*interval '1 second') q,countif(pipeline_duration is null) nu,count(distinct pipeline_commit_sha) nc from read_parquet(?) group by all) select countif(q>1),countif(nu>0),countif(nc>1) from z""",[filesd]).fetchone()
   writer.writerow([name,d,*v[0],*v[1][2:],*chk,db.execute("select countif(env='<unknown>') from c").fetchone()[0]])
  db.execute('insert into h select env,test,?::date,deadline,count(*),countif(t) from c where ok and deadline is not null group by all',[d])
 print(name,dates[0],len(dates),flush=True)
