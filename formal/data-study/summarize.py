"""Frozen daily policy comparisons, two-day resampling, and integrity checks."""
import csv
import itertools
import math
import random

import duckdb
from run import ROOT, POLICIES, REGIMES, PROJECTS

def save(name, rows):
    with (ROOT/name).open('w',newline='') as out:
        w=csv.DictWriter(out,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def percentile(values,q):
    vals=sorted(values)
    idx=q*(len(vals)-1)
    return vals[math.floor(idx)]*(1-(idx%1))+vals[math.ceil(idx)]*(idx%1)

def profile(con,files):
    return con.execute("""
        select count(*) as n,countif(eligible) as eligible_n,
               sum(attempts)::bigint as raw_rows, sum(attempts-distinct_attempts)::bigint as duplicate_attempts,
               countif(eligible and attempts>1) valid_repeats,
               countif(eligible and n_pass between 1 and attempts-1) mixed,
               countif(eligible and first_fail<>last_fail) endpoints_differ,
               countif(eligible and preterminal_pass_count>0) pass_before_terminal,
               countif(env='<unknown>') as unknown_env,countif(audit_cost_s is null) as null_cost,
               count(distinct pipeline_id) pipelines, count(distinct job_id) jobs from read_parquet(?)
        """,[files]).fetchone()

def main():
    con=duckdb.connect()
    con.execute('set threads=2')
    daily=[]; profiles=[]; records=[]; selection=[]
    names='n eligible_n raw_rows duplicate_attempts valid_repeats mixed endpoints_differ pass_before_terminal unknown_env null_cost pipelines jobs'.split()
    for project in PROJECTS:
        directory=ROOT/'ledger'/project
        for i,p in enumerate(sorted(directory.glob('*.parquet')),1):
            meta=dict(project=project,day=p.stem,warmup=i<=2)
            stats=profile(con,str(p)); prof=dict(zip(names,stats))
            profiles.append({**meta,**prof})
            # Any different budget spends across policies would invalidate the comparison.
            for a in POLICIES:
                incorrect=con.execute(f"""select count(*) from (
                    select pipeline_id,job_id,env,countif(selected_{a}) k,ceil(count(*)/4.0) q
                    from read_parquet(?) group by all having k<>q)""",[str(p)]).fetchone()[0]
                assert incorrect==0,(project,p,a)
            if i<=2: continue
            for target in REGIMES:
                for a in POLICIES:
                    total, k, hits = con.execute(f"""select countif({target}), countif(selected_{a}),countif(selected_{a} and {target}) from read_parquet(?)""",[str(p)]).fetchone()
                    selection.append({**meta,'target':target,'policy':a,'n':prof['n'],'eligible_failures':total,'selected':k,'eligible_hits':hits})
                for a,b in itertools.combinations(POLICIES[:3],2):
                    diff,neg,pos=con.execute(f"""select
                      sum((selected_{a}::int-selected_{b}::int)*coalesce({target}::int,0))::bigint,
                      countif(not eligible and selected_{b} and not selected_{a}),
                      countif(not eligible and selected_{a} and not selected_{b})
                      from read_parquet(?)""",[str(p)]).fetchone()
                    daily.append({**meta,'target':target,'a':a,'b':b,'n':prof['n'],'d':diff,'lower':diff-neg,'upper':diff+pos})
    for (pr,target,a,b), rows in itertools.groupby(sorted(daily,key=lambda r:(r['project'],r['target'],r['a'],r['b'],r['day'])),lambda r:(r['project'],r['target'],r['a'],r['b'])):
        rows=list(rows)
        assert len(rows)==8
        rng=random.Random(20261130)
        reps=[]
        for _ in range(2000):
            indices=[]
            for _ in range(4):
                j=rng.randrange(7)
                indices.extend((j,j+1))
            reps.append(1000*sum(rows[j]['d'] for j in indices)/sum(rows[j]['n'] for j in indices))
        n=sum(r['n'] for r in rows)
        d=sum(r['d'] for r in rows)
        lo=sum(r['lower'] for r in rows); hi=sum(r['upper'] for r in rows)
        records.append(dict(project=pr,target=target,a=a,b=b,n=n,d=d,delta_per_1k=1000*d/n,
                            partial_low=lo,partial_high=hi,ci_025=percentile(reps,.025),ci_975=percentile(reps,.975)))
    save('daily.csv',daily); save('profile.csv',profiles); save('results.csv',records); save('policy_hits.csv',selection)
if __name__=='__main__':
    main()
