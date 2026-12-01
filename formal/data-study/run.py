"""Generate candidate-level ledgers and fixed-budget, leakage-aware replay statistics."""
import hashlib
import os
from pathlib import Path

import duckdb

ROOT=Path(__file__).resolve().parent
POLICIES=('rate','last','hash','rate_first','last_first')
REGIMES=('first_fail','last_fail','any_fail')
PROJECTS={'microsoft-playwright':'2024-08','cqse-teamscale':'2024-02'}

def checked_sources(project, day, sources):
    files=[(p,h) for p,h in sources.items() if p.parent.name==project and p.name.startswith(day)]
    assert files, (project, day)
    for p,h in files:
        assert hashlib.sha512(p.read_bytes()).hexdigest()==h
    return [str(p) for p,h in files]

def aggregate(conn,files,day):
    # A shard is associated with a creation date. Explicitly check this invariant.
    mismatch=conn.execute("select count(*) from read_parquet(?) where pipeline_created_at::date <> ?::date or pipeline_created_at is null",[files,day]).fetchone()[0]
    assert mismatch==0, (day,'pipeline dates outside declared period',mismatch)
    conn.execute("""
      create or replace temp table candidates as
      select pipeline_id, job_id, coalesce(test_case_environment,'<unknown>') as env,
             test_case_name as test, first(pipeline_commit_sha) as commit_sha,
             count(*)::integer as attempts,count(distinct retry_count)::integer as distinct_attempts,
             countif(generic_result='pass-like')::integer as n_pass,
             arg_min(generic_result='fail-like',retry_count) as first_fail,
             arg_max(generic_result='fail-like',retry_count) as last_fail,
             bool_or(generic_result='fail-like') as any_fail,
             case when count(duration)=count(*) then sum(duration) end as audit_cost_s,
             count(*) = count(distinct retry_count) and min(retry_count)=0
                 and max(retry_count)=count(*)-1 and countif(generic_result in ('pass-like','fail-like'))=count(*)
                 and pipeline_id is not null and job_id is not null and test is not null as eligible,
             max(pipeline_created_at + pipeline_duration * interval '1 second') as finish
      from read_parquet(?) group by pipeline_id,job_id,env,test
    """, [files])

def schedules(conn,day,project,target):
    # Only groups whose entire pipeline is reported complete by midnight enter history.
    conn.execute("""create or replace temp table learned as
       with by_day as (
         select env,test,day,sum(f0) f0, sum(f1) f1,sum(n) n
         from histories where finish <= ?::timestamp and day < ?::date group by env,test,day)
       select env,test,(1+sum(f1))/(2+sum(n)) as rate,arg_max(f1/n,day) as last,
              (1+sum(f0))/(2+sum(n)) as rate_first,arg_max(f0/n,day) as last_first
       from by_day group by env,test
     """,[day,day])
    ranks=[f"row_number() over(partition by pipeline_id,job_id,env order by coalesce({p},0.5) desc, tiebreak,test)" if p!='hash'
           else "row_number() over(partition by pipeline_id,job_id,env order by tiebreak,test)" for p in POLICIES]
    sels=", ".join(f"{r} <= budget as selected_{p}" for p,r in zip(POLICIES,ranks))
    conn.execute(f"""copy (
        with scored as (
           select c.*, l.* exclude(env,test),hash(20261130,pipeline_id,job_id,c.env,c.test) tiebreak,
                  ceil(count(*) over(partition by pipeline_id,job_id,c.env)/4.0)::integer budget
           from candidates c left join learned l using(env,test))
        select '{project}' as project,DATE '{day}' as day, pipeline_id,job_id,env,test,
               commit_sha as "commit", eligible, attempts,distinct_attempts,n_pass,
               case when eligible then n_pass - (not last_fail)::int end as preterminal_pass_count,
               case when eligible then first_fail end as first_fail,
               case when eligible then last_fail end as last_fail,
               case when eligible then any_fail end as any_fail,
               audit_cost_s, {sels}
        from scored order by pipeline_id,job_id,env,test
    ) to '{target}' (format parquet,compression zstd)""")

def run(project,month):
    conn=duckdb.connect()
    conn.execute("set memory_limit='2GB'")
    conn.execute("set threads=2")
    conn.execute("set preserve_insertion_order=false")
    conn.execute("""create temp table histories(
             env varchar,test varchar, day date,finish timestamp,n integer,f0 integer,f1 integer)""")
    sources={ROOT/path:digest for digest,path in (s.split() for s in (ROOT/'sources.sha512').read_text().splitlines())}
    directory=ROOT/'ledger'/project
    directory.mkdir(parents=True,exist_ok=True)
    for i in range(1,11):
        day=f'{month}-{i:02d}'
        target=directory/(day+'.parquet')
        temp=target.with_suffix('.part')
        aggregate(conn,checked_sources(project,day,sources),day)
        schedules(conn,day,project,temp)
        os.replace(temp,target)
        conn.execute("""insert into histories select env,test,?::date,finish,count(*),
                 countif(first_fail),countif(last_fail) from candidates where eligible and finish is not null
                 group by env,test,finish""",[day])
        print(project,day,target.stat().st_size,flush=True)
    conn.close()
if __name__=='__main__':
    import sys
    for p in (sys.argv[1:] or list(PROJECTS)):
        run(p,PROJECTS[p])
