"""Window-specific identity recurrence and fixed-list native-status contrasts."""
import csv
from pathlib import Path
import duckdb
out=Path(__file__).resolve().parent
s=out.parent
ds=s.parent/'formal/data-study'
db=duckdb.connect(config={'threads':'2','memory_limit':'1500MB'})
with (out/'overlap.csv').open('w') as f, (out/'native-status.csv').open('w') as native:
 w=csv.writer(f);w.writerow('window scored_offers seen_prior_in_window distinct_history_keys repeated_on_scored_dates distinct_scored_commits recurring_commits_on_scored_dates'.split())
 v=csv.writer(native);v.writerow('window day expected_failure_attempts generic_terminal generic_ever native_terminal native_ever'.split())
 frames=[(b/'data/raw',s,n,'','9') for b,ss in [(ds,['cqse-teamscale','microsoft-playwright']),(ds/'replication',['cqse-teamscale','microsoft-playwright','gitlab-org-gitlab'])] for s in ss for n in [s]]+[(s/'temporal/data/raw','cqse-teamscale','ts-gap','2024-02-11','2024-03-09'),(s/'temporal/data/raw','cqse-teamscale','late','2024-03-24','2024-03-31'),(s/'temporal/data/raw','microsoft-playwright','pw-gap','2024-08-11','2024-09-09')]
 for base,project,name,first,last in frames:
  files=sorted(str(x) for x in (base/project).glob('*.parquet') if first<=x.name[:10]<=last)
  days=sorted({Path(x).name[:10] for x in files})
  db.execute("""create or replace table candidates as select distinct pipeline_created_at::date d,pipeline_id,job_id,coalesce(test_case_environment,'<unknown>') env,test_case_name test,pipeline_commit_sha rev from read_parquet(?)""",[files])
  db.execute("create or replace table keyed as select d,env,test,count(*) n from candidates group by all")
  vals=db.execute("""with k as (select env,test,min(d) first_day from keyed group by all), q as (select sum(n),sum(if(d>first_day,n,0)) from keyed join k using(env,test) where d>=?::date), a as (select env,test,count(*) nd from keyed where d>=?::date group by all), revs as (select rev,count(distinct d) nd from candidates where d>=?::date and rev is not null group by all) select q.*,(select count(*) from a),(select countif(nd>1) from a),(select count(*) from revs),(select countif(nd>1) from revs) from q""",[days[2]]*3).fetchone()
  w.writerow([name+'@'+days[0],*vals])
  if project=='microsoft-playwright' and name==project:
   for d in days[2:]:
    raw=[x for x in files if Path(x).name.startswith(d)];ledger=base.parents[1]/'ledger'/project/(d+'.parquet')
    vals=db.execute("""with native as (select pipeline_id,job_id,test_case_environment env,test_case_name test,arg_max(result in ('failed','timedOut','interrupted'),retry_count) term,bool_or(result in ('failed','timedOut','interrupted')) ever,countif(result='failed' and generic_result='pass-like') expected from read_parquet(?) group by 1,2,3,4), z as (select *,selected_rate::int-selected_last::int w from read_parquet(?) join native using(pipeline_id,job_id,env,test) where eligible) select sum(expected),sum(if(last_fail,w,0)),sum(if(any_fail,w,0)),sum(if(term,w,0)),sum(if(ever,w,0)) from z""",[raw,str(ledger)]).fetchone()
    v.writerow([name,d,*vals])
