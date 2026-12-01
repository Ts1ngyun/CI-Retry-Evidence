"""Compare analyses on identical frozen scoring dates. GitLab has one window."""
import csv
import itertools
from pathlib import Path

out = Path(__file__).resolve().parent
def read(filename):
    with (out/filename).open() as stream:
        return list(csv.DictReader(stream))

frozen = read('prom-audit-c-results.csv')
projects = {'ts-gap':'cqse-teamscale', 'pw-gap':'microsoft-playwright','late':'cqse-teamscale'}
continuous = {(r['project'],r['date']):r for r in read('prom-audit-c-continuous.csv')}

with (out/'window-summary.csv').open('w') as file:
    writer = csv.writer(file)
    writer.writerow('window start end days design terminal ever strict material'.split())
    for group, members in itertools.groupby(frozen,lambda r:r['project']):
        rows = list(members)
        linked = [continuous.get((projects.get(group,group), r['date']),r) for r in rows]
        for design,source,prefix in [('reset',rows,''),('reset+24h',rows,'lag'),('carry',linked,''),('carry+24h',linked,'lag')]:
            a,b=('terminal','ever') if not prefix else ('lagterm','lagever')
            t=[int(r[a]) for r in source]; e=[int(r[b]) for r in source]
            rev=[i for i in range(len(rows)) if t[i]*e[i]<0]
            material=sum(1000*min(abs(t[i]),abs(e[i]))>=int(rows[i]['offered']) for i in rev)
            writer.writerow([group,rows[0]['date'],rows[-1]['date'],len(rows),design,sum(t),sum(e),len(rev),material])
