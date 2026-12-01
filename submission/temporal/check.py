"""Check the frame, uploaded bytes, signed contrasts and reported temporal sensitivities."""
import csv
import hashlib
import json
import random
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
frame = {}
for line in (HERE / 'author.sha512').read_text().splitlines():
    digest, rel = line.split()
    path = Path(rel)
    if path.parts[:2] == ('data', 'raw'):
        frame[path] = digest
dates = {
    'late': ('cqse-teamscale', '2024-03-24', '2024-03-31'),
    'ts-gap': ('cqse-teamscale', '2024-02-11', '2024-03-09'),
    'pw-gap': ('microsoft-playwright', '2024-08-11', '2024-09-09'),
}
with (HERE / 'days.csv').open() as source:
    daily = list(csv.DictReader(source))
results = json.loads((HERE / 'results.json').read_text())
assert {r['name'] for r in results} == set(dates)
covered = set()
for result in results:
    window = result['name']
    project, first, last = dates[window]
    files = sorted(p for p in frame if p.parent.name == project and first <= p.name[:10] <= last)
    observed = sorted({p.name[:10] for p in files})
    for path in files:
        assert hashlib.sha512((HERE / path).read_bytes()).hexdigest() == frame[path], path
    covered.update(files)
    rows = [r for r in daily if r['window'] == window]
    days = [r['day'] for r in rows]
    assert days == observed[2:]
    assert (days[0], days[-1], len(days)) == (result['first'], result['last'], result['scored'])
    for key in ('offered', 'ever', 'recoveries', 'terminal'):
        assert sum(int(r[key]) for r in rows) == result[key]
    strict = [r for r in rows if int(r['ever']) * int(r['terminal']) < 0]
    assert len(strict) == result['strict']
    assert sum(min(abs(int(r['ever'])), abs(int(r['terminal']))) * 1000 >= int(r['offered']) for r in strict) == result['material']
    assert result['uncertain'] == [result['ever'] + sum(int(r[key]) for r in rows) for key in ('unresolved_lo','unresolved_hi')]
    offsets = [date.fromisoformat(d) for d in days]
    blocks = [list(range(k,k+7)) for k in range(len(days)-6) if offsets[k+6]-offsets[k] == timedelta(days=6)]
    assert len(blocks) == result['seven_day_blocks']
    if len(blocks)>1:
        rng = random.Random(20261201)
        draws = []
        for _ in range(4000):
            sampled = sum((rng.choice(blocks) for _ in range((len(days)+6)//7)), [])[:len(days)]
            draws.append(1000*sum(int(rows[i]['ever'])-int(rows[i]['terminal']) for i in sampled)/sum(int(rows[i]['offered']) for i in sampled))
        ordered = sorted(draws)
        assert result['moving_week_percentiles'] == [ordered[99],ordered[3899]]
    else:
        assert result['moving_week_percentiles'] is None
    print(f'{window}: {len(days)} dates, {len(blocks)} consecutive seven-day blocks covering {len(set().union(*blocks))} dates')
assert {p.relative_to(HERE) for p in (HERE/'data/raw').rglob('*.parquet')} == covered
print(f'Verified {len(covered)} raw shards against the upstream SHA-512 manifest.')
