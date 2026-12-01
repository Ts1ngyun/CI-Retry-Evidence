"""Reconstruct scores at three budgets from checksum-verified archived executions."""
import csv
import hashlib
import itertools
from datetime import datetime, timedelta
import json
from pathlib import Path
import duckdb

OUT = Path(__file__).resolve().parent
BASE = OUT.parents[1] / 'formal' / 'data-study'
POLICIES = ('rate', 'last', 'hash')
FIELDS = 'cohort day budget a b offered terminal ever unresolved_a unresolved_b'.split()


def manifest(root, project):
    if project == 'gitlab-org-gitlab':
        records = json.loads((root / 'gitlab-projections.json').read_text())
        return {root / 'data/raw' / project / (r['day'] + '_000.parquet'): r['sha512_projection'] for r in records}
    entries = [line.split() for line in (root / 'sources.sha512').read_text().splitlines()]
    return {root / path: digest for digest, path in entries if Path(path).parent.name == project}


def replay(root, project, writer, *, lag_hours=0, budgets=(10, 25, 50), policies=POLICIES):
    db = duckdb.connect(config={'threads': '2', 'memory_limit': '1800MB'})
    db.execute("create table history(env varchar,test varchar,d date,finish timestamp,n bigint,f bigint)")
    files = manifest(root, project)
    days = sorted({p.name[:10] for p in files})
    assert len(days) == 10
    cohort = project + '-' + days[0][:7]
    for index, day in enumerate(days):
        paths = [p for p in files if p.name.startswith(day)]
        for p in paths:
            with p.open('rb') as stream:
                assert hashlib.file_digest(stream, 'sha512').hexdigest() == files[p]
        db.execute("""
          create or replace table cand as
          select pipeline_id,job_id,coalesce(test_case_environment,'<unknown>') env,
                 test_case_name test, max(pipeline_created_at + interval '1 second' * pipeline_duration) finish,
                 count(*)=count(distinct retry_count) and min(retry_count)=0 and max(retry_count)=count(*)-1
                    and countif(generic_result in ('pass-like','fail-like'))=count(*) and pipeline_id is not null
                    and job_id is not null and test is not null ok,
                 bool_or(generic_result='fail-like') ever, arg_max(generic_result='fail-like',retry_count) term
          from read_parquet(?) group by pipeline_id,job_id,env,test""", [[str(p) for p in paths]])
        if index >= 2:
            db.execute("""
              create or replace table ranked as with perday as
                (select env,test,d,sum(n) n,sum(f) f from history where finish <= ?::timestamp group by env,test,d),
              scores as (select env,test,(1+sum(f))/(2+sum(n)) rate,arg_max(f/n,d) recent from perday group by env,test),
              base as (select cand.*,scores.rate,recent,hash(20261130,pipeline_id,job_id,env,test) tie
                       from cand left join scores using(env,test))
              select ok,ever,term, count(*) over (batch) total,
                    row_number() over (batch order by coalesce(rate,0.5) desc,tie,test) as rate,
                    row_number() over (batch order by coalesce(recent,0.5) desc,tie,test) as last,
                    row_number() over (batch order by tie,test) as hash
              from base window batch as (partition by pipeline_id,job_id,env)
              """, [datetime.fromisoformat(day) - timedelta(hours=lag_hours)])
            for pct in budgets:
                budget = f'((total * {pct} + 99) // 100)'
                for a, b in itertools.combinations(policies, 2):
                    vals = db.execute(f"""
                      with weighted as (select *, ({a}<={budget})::int - ({b}<={budget})::int w from ranked)
                      select count(*),sum(if(ok and term,w,0)),sum(if(ok and ever,w,0)),
                             countif(not ok and w=1),countif(not ok and w=-1) from weighted""").fetchone()
                    writer.writerow([cohort,day,pct,a,b,*vals])
        db.execute("""insert into history select env,test,?::date,finish,count(*),countif(term) from cand
                     where ok and finish is not null group by env,test,finish""",[day])
        print(cohort, day, 'verified and replayed', flush=True)
    db.close()


if __name__ == '__main__':
    with (OUT / 'daily.csv').open('w',newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(FIELDS)
        for root in (BASE, BASE / 'replication'):
            for path in sorted((root / 'ledger').iterdir()):
                if path.is_dir():
                    replay(root,path.name,writer)
