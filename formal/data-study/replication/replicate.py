"""Apply the unchanged frozen V1 SQL and analysis to the V2 date manifest."""
import hashlib,json,os,sys
from pathlib import Path
import duckdb

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
import download,run,summarize
PROJECTS=('cqse-teamscale','microsoft-playwright','gitlab-org-gitlab')
def verified_files(project):
    if project!='gitlab-org-gitlab':
        entries={ROOT/path:h for h,path in (s.split() for s in (ROOT/'sources.sha512').read_text().splitlines())}
    else:
        entries={ROOT/'data/raw'/project/(d['day']+'_000.parquet'):d['sha512_projection']
                 for d in json.loads((ROOT/'gitlab-projections.json').read_text())}
    entries={p:h for p,h in entries.items() if p.parent.name==project}
    dates=sorted(set(p.name[:10] for p in entries))
    assert len(dates)==10
    return [(day,run.checked_sources(project,day,entries)) for day in dates]

def replay(project):
    db=duckdb.connect()
    db.execute("set memory_limit='2GB'")
    db.execute("set threads=2")
    db.execute("set preserve_insertion_order=false")
    db.execute("""create temp table histories(env varchar,test varchar,day date,finish timestamp,n integer,f0 integer,f1 integer)""")
    dest=ROOT/'ledger'/project
    dest.mkdir(parents=True,exist_ok=True)
    for day,files in verified_files(project):
        run.aggregate(db,files,day)
        temp=dest/(day+'.part')
        run.schedules(db,day,project,temp)
        os.replace(temp,dest/(day+'.parquet'))
        db.execute("""insert into histories select env,test,?::date,finish,count(*),
                   countif(first_fail),countif(last_fail) from candidates where eligible and finish is not null group by env,test,finish""",[day])
        print(project,day,flush=True)
    db.close()

if __name__=='__main__':
    which=sys.argv[1:]
    if which==['download']:
        from concurrent.futures import ThreadPoolExecutor
        download.ROOT=ROOT
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(download.fetch,(ROOT/'sources.sha512').read_text().splitlines()))
    elif which and which[0]=='summarize':
        summarize.ROOT=ROOT
        summarize.PROJECTS=which[1:] or PROJECTS
        summarize.main()
    else:
        for project in which or PROJECTS:
            replay(project)
