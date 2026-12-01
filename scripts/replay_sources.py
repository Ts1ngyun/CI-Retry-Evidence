"""Rebuild selected frozen analyses in a separate private working directory."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / 'sources'
DATA = Path('formal/data-study')
REP = DATA / 'replication'
PAIR = Path('formal/paired-ci')
COST = Path('submission/audit-cost')
TEMP = Path('submission/temporal')
STATS = Path('submission/statistics')
AUDIT = Path('submission/audit-statistics')
PROJECTS = ['cqse-teamscale', 'microsoft-playwright']


def read(path):
    return json.loads(path.read_bytes())


def check(condition, message):
    if not condition:
        raise ValueError(str(message))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


WINDOWS = [('cqse-teamscale','2024-03-24','2024-03-31'),
           ('cqse-teamscale','2024-02-11','2024-03-09'),
           ('microsoft-playwright','2024-08-11','2024-09-09')]


def originals(route):
    """Exact relative filenames eligible for reuse across isolated runs."""
    if route == 'statistics':
        for dependency in ('tum','gitlab','temporal'):
            yield from originals(dependency)
    elif route == 'tum':
        for base in (DATA,REP):
            for line in (ROOT/base/'sources.sha512').read_text().splitlines():
                yield base/line.split()[1]
    elif route == 'gitlab':
        for name in read(SOURCES/'ranges.json'):
            yield REP/'range-cache'/Path(name).with_suffix('.bin')
    elif route == 'temporal':
        for line in (ROOT/TEMP/'author.sha512').read_text().splitlines():
            path = Path(line.split()[1])
            if any(path.parent.name==p and lo<=path.name[:10]<=hi for p,lo,hi in WINDOWS):
                yield TEMP/path
    elif route == 'nightly':
        for e in read(SOURCES/'nightly.json'):
            yield PAIR/'cache'/(e['job']+'-'+e['kind'])
    elif route == 'consumer':
        for e in read(SOURCES/'consumer.json'):
            yield Path('consumer/cache')/(str(e['job'])+'-'+Path(e['name']).name)
        yield Path('cbioportal/consumer-237303.txt')
        yield Path('consumer/analyze-source.mjs.txt')
    elif route == 'camel':
        for e in read(SOURCES/'camel.json')['archives']:
            yield Path('camel')/(e['id']+'.zip')
        yield Path('camel/collect-flakes.py')


def prepare(parent,route,cache):
    check(parent != ROOT and ROOT not in parent.parents, 'Choose a private directory outside the release.')
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=route+'-',dir=parent))
    print(f'Replay directory: {work}',flush=True)
    stage(work)
    if cache is not None:
        check(cache.is_dir(), f'Cache directory missing: {cache}')
        for relative in originals(route):
            src = cache/relative
            if src.is_file():
                dst = work/relative
                dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(src,dst)
    return work


def stage(work):
    # Install only code and frozen input inventories. Recomputed outputs must be created by the analysis.
    paths = list((ROOT/'formal').rglob('*.py')) + list((ROOT/'submission').rglob('*.py'))
    paths += [ROOT/p for p in (DATA/'sources.sha512', REP/'sources.sha512', REP/'gitlab-sources.sha512',
                               TEMP/'author.sha512', PAIR/'inventory.csv')]
    for src in paths:
        dst = work / src.relative_to(ROOT)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    shutil.copyfile(SOURCES/'check_coverage.py', work/REP/'check_coverage.py')
    clock = work/'submission/clock'
    clock.mkdir(exist_ok=True)
    shutil.copyfile(SOURCES/'daily-comparison.csv', clock/'daily-comparison.csv')


def run(work, script, *args, output=None):
    command = [sys.executable, str(work/script), *args]
    if output:
        with (work/output).open('wb') as stream:
            subprocess.run(command, cwd=work, stdout=stream, check=True)
    else:
        subprocess.run(command, cwd=work, check=True)


def match(work, *paths):
    saved = read(SOURCES/'outputs.json')
    for p in paths:
        expected = saved[str(p)] if str(p) in saved else digest(ROOT/p)
        check(digest(work/p) == expected, f'Published result mismatch: {p}')


def acquire(path, entry, args, github_id=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and digest(path) == entry['sha256']:
        return
    check(not args.offline, f'Missing or changed cached input: {path.name}')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        part = Path(tmp.name)
    try:
        if github_id:
            with part.open('wb') as f:
                subprocess.run(['gh','api',f'repos/apache/camel/actions/artifacts/{github_id}/zip'],stdout=f,check=True)
        else:
            subprocess.run(['curl','--fail','--location','--silent','--show-error','--retry','2',
                            '--max-time','180','--output',str(part),'-H','Accept: '+entry.get('accept','*/*'),entry['url']],check=True)
        check(digest(part)==entry['sha256'], f'Upstream SHA-256 mismatch: {path.name}')
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def check_subset(work, route):
    for name, expected in read(SOURCES/'replication-subsets.json')[route].items():
        check(digest(work/REP/name)==expected, f'Replication subset changed: {route}/{name}')


def tum(work, args):
    for base in (DATA, REP):
        manifest = (work/base/'sources.sha512').read_text().splitlines()
        if args.offline:
            for line in manifest:
                expected, name = line.split()
                check(hashlib.sha512((work/base/name).read_bytes()).hexdigest()==expected, name)
        else:
            run(work, base/('download.py' if base==DATA else 'resume_download.py'))
    run(work, DATA/'run.py')
    run(work, DATA/'summarize.py')
    match(work, *(DATA/(n+'.csv') for n in ('daily','results','profile','policy_hits')))
    run(work, REP/'replicate.py', *PROJECTS)
    run(work, REP/'replicate.py', 'summarize', *PROJECTS)
    check_subset(work, 'tum')


def gitlab(work, args):
    for name, meta in read(SOURCES/'ranges.json').items():
        sidecar = work/REP/'range-cache'/name
        sidecar.parent.mkdir(parents=True, exist_ok=True)
        sidecar.write_text(json.dumps(meta))
        if args.offline:
            check(digest(sidecar.with_suffix('.bin'))==meta['sha256'], name)
    run(work, REP/'gitlab_ranges.py')
    # PyArrow unique() can vary the order of IDs. Byte-level projected files are pinned separately.
    expected = read(ROOT/REP/'gitlab-projections.json')
    actual = read(work/REP/'gitlab-projections.json')
    for rows in (expected, actual):
        for r in rows:
            for k in ('pipeline_ids_complete','pipeline_ids_all'):
                r[k].sort()
    check(actual==expected, 'GitLab projection differs from release')
    run(work, REP/'check_coverage.py')
    run(work, REP/'replicate.py', 'gitlab-org-gitlab')
    run(work, REP/'replicate.py', 'summarize','gitlab-org-gitlab')
    check_subset(work, 'gitlab')
    run(work, AUDIT/'footer.py')
    run(work, STATS/'footer.py')
    match(work, AUDIT/'footer.csv', STATS/'footer-coverage.csv')


def temporal(work, args):
    if args.offline:
        # Verify the entire selected temporal input frame before calling the downloader.
        for line in (work/TEMP/'author.sha512').read_text().splitlines():
            expected, name = line.split()
            path = Path(name)
            if any(path.parent.name==p and lo<=path.name[:10]<=hi for p,lo,hi in WINDOWS):
                check(hashlib.sha512((work/TEMP/path).read_bytes()).hexdigest()==expected,name)
    run(work, TEMP/'run.py')
    run(work, TEMP/'check.py')
    match(work, TEMP/'days.csv', TEMP/'results.json')


def statistics(work, args):
    for rebuild in (tum, gitlab, temporal):
        rebuild(work, args)
    run(work, REP/'replicate.py','summarize',*PROJECTS,'gitlab-org-gitlab')
    match(work, *(REP/(n+'.csv') for n in ('daily','results','profile','policy_hits')))
    for base, script in [(AUDIT,'inputs'),(STATS,'replay'),(STATS,'summarize'),(STATS,'verify_effects'),
                         (AUDIT,'prom-audit-c-sql'),(AUDIT,'prom-audit-c-continuous'),(AUDIT,'window_summary'),
                         (AUDIT,'overlap')]:
        run(work, base/(script+'.py'))
    run(work, STATS/'opportunity.py',output=STATS/'opportunity.csv')
    run(work, STATS/'margins.py',output=STATS/'margins.json')
    match(work, *(STATS/n for n in ('daily.csv','effects.csv','opportunity.csv','margins.json')),
          *(AUDIT/n for n in ('prom-audit-c-results.csv','prom-audit-c-continuous.csv','window-summary.csv',
                              'overlap.csv','native-status.csv')))


    # Rebuild all three policy tables against the five freshly generated ledgers.
    method = Path('formal/method/minimax')
    required = [arg for cohort in ('teamscale','playwright','teamscale_later','playwright_later','gitlab_projection')
                for arg in ('--require',cohort)]
    for script in ('minimax.py','crossed_study.py'):
        run(work, method/script, *required)
    match(work, *(method/name for name in ('crossed.csv','fixed.csv','universal.csv')))


def nightly(work,args):
    for e in read(SOURCES/'nightly.json'):
        path = work/PAIR/'cache'/(e['job']+'-'+e['kind'])
        acquire(path,e,args)
        path.with_name(path.name+'.sha256').write_text(e['sha256']+'\n')
    for script in ('analyze.py','xml_check.py','size.py'):
        run(work,PAIR/script)
    run(work,COST/'surface.py')
    for script in ('study','fields','lifecycle'):
        name = 'results' if script=='study' else script
        run(work,COST/(script+'.py'),output=COST/(name+'.json'))
    for mode,name in [('sizes','cost-sizes.json'),('ledger','cost-ledger.json')]:
        run(work,COST/'cost-ledger.py',mode,output=COST/name)
    match(work, *(PAIR/(n+'.csv') for n in ('summary','matches','daily','xml-independent-replay')),
          *(COST/(n+'.json') for n in ('results','fields','lifecycle','counts','cost-sizes','cost-ledger')))


def consumer(work,args):
    base = work/'consumer'
    cache = base/'cache'
    cache.mkdir(parents=True,exist_ok=True)
    frame = read(SOURCES/'consumer/frame.json')
    jobs = {r['job']:dict(r,reports={}) for r in frame}
    for e in read(SOURCES/'consumer.json'):
        path = cache/(str(e['job'])+'-'+Path(e['name']).name)
        acquire(path,e,args)
        packed = path.with_name(path.name+'.gz')
        packed.write_bytes(gzip.compress(path.read_bytes(),mtime=0))
        jobs[e['job']]['reports'][e['name']] = dict(file=str(packed.relative_to(base)),
                                                    bytes=path.stat().st_size,sha256=e['sha256'])
    (base/'manifest.json').write_text(json.dumps(list(jobs.values())))
    report, source = read(SOURCES/'consumer/auxiliary.json')
    published = work/'cbioportal/consumer-237303.txt'
    acquire(published,report,args)
    acquire(base/'analyze-source.mjs.txt',source,args)
    for name in ('replay.py','original-kernel.cjs'):
        shutil.copyfile(SOURCES/'consumer'/name,base/name)
    run(work,Path('consumer/replay.py'),output=Path('consumer/comparison.json'))
    result = read(base/'comparison.json')
    native,terminal,marker = (result['variants'][m] for m in ('native','terminal','marker'))
    check(result['published_matched'] and native==marker and [len(native),len(terminal)]==[6,4],
          'Consumer decisions differ')
    check(len(result['input_pipelines'])==13 and len(native)*13==sum(len(r['history']) for r in native),
          'Unexpected consumer history window')
    print('13 inputs; 6 native, 4 terminal, 6 marker decisions; 78 published history cells.')


def camel(work,args):
    from importlib.util import spec_from_file_location, module_from_spec
    manifest = read(SOURCES/'camel.json')
    base = work/'camel'
    for e in manifest['archives']:
        acquire(base/(e['id']+'.zip'),e,args,github_id=e['id'])
    source = read(SOURCES/'camel/collector.json')
    source['url'] = f"https://api.github.com/repos/apache/camel/contents/{source['path']}?ref={source['revision']}"
    source['accept'] = 'application/vnd.github.raw+json'
    path = base/'collect-flakes.py'
    acquire(path,source,args)
    spec = spec_from_file_location('match_archives',SOURCES/'camel/match_archives.py')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    module.compare(base,manifest,read(SOURCES/'camel/comment-hashes.json'),path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    routes = dict(tum=tum,gitlab=gitlab,temporal=temporal,statistics=statistics,nightly=nightly,
                  consumer=consumer,camel=camel)
    parser.add_argument('route',choices=['init',*routes])
    parser.add_argument('--work',required=True,type=Path,help='private directory outside this release')
    parser.add_argument('--cache',type=Path,help='read only manifest-listed original inputs from this prior run')
    parser.add_argument('--offline',action='store_true',help='require previously acquired original bytes')
    args = parser.parse_args()
    check(__debug__ and not os.environ.get('PYTHONOPTIMIZE'),'Enable Python assertions')
    os.umask(0o077)
    sys.dont_write_bytecode = True
    work = prepare(args.work.resolve(),args.route,args.cache)
    if args.route!='init':
        if args.route in ('tum','gitlab','temporal','statistics'):
            import duckdb, pyarrow
            check((duckdb.__version__,pyarrow.__version__)==('1.4.3','26.0.1'),'Install formal/requirements.txt')
        routes[args.route](work,args)
        print(f'{args.route} verified.')


if __name__=='__main__':
    main()
