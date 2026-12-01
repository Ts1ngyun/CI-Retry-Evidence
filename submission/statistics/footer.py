"""Compute deterministic coverage bounds directly from the cached Parquet footers."""
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1] / 'formal/data-study/replication'
groups = defaultdict(list)
expected = {Path(line.split()[1]).stem for line in (ROOT/'gitlab-sources.sha512').read_text().splitlines()}
paths = sorted((ROOT/'range-cache').glob('*/footer.bin'))
assert expected == {p.parent.name for p in paths}
for path in paths:
    contents = path.read_bytes()
    receipt = json.loads(path.with_suffix('.json').read_text())
    assert hashlib.sha256(contents).hexdigest() == receipt['sha256']
    metadata = pq.read_metadata(pa.BufferReader(b'PAR1' + contents))
    ix = metadata.schema.names.index('pipeline_id')
    for j in range(metadata.num_row_groups):
        rg = metadata.row_group(j)
        stats = rg.column(ix).statistics
        assert stats.has_min_max and stats.null_count == 0
        groups[path.parent.name[:10]].append((rg.num_rows,stats.min,stats.max))
rows = []
for day, ranges in sorted(groups.items()):
    table = pq.read_table(ROOT/'data/raw/gitlab-org-gitlab'/f'{day}_000.parquet',columns=['pipeline_id','pipeline_created_at'])
    lo, hi = pa.compute.min_max(table['pipeline_id']).as_py().values()
    total = sum(n for n,a,b in ranges)
    below = sum(n for n,a,b in ranges if b < lo)
    above = sum(n for n,a,b in ranges if a > hi)
    times = pa.compute.min_max(table['pipeline_created_at']).as_py()
    rows.append(dict(day=day,groups=len(ranges),source=total,kept=table.num_rows,
                     min_pipeline=lo,max_pipeline=hi,earliest_creation=times['min'],latest_creation=times['max'],
                     proven_below=below,proven_above=above,below_pct=100*below/total,kept_pct=100*table.num_rows/total))
with (OUT/'footer-coverage.csv').open('w',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
print('footers',len(paths),'groups',sum(r['groups'] for r in rows))
for r in rows:
    print(r['day'],r['earliest_creation'],r['latest_creation'],round(r['below_pct'],3),round(r['kept_pct'],3))
print('source',sum(r['source'] for r in rows),'certified below',sum(r['proven_below'] for r in rows))
