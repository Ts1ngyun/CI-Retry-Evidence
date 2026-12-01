"""Verify retained IDs cannot occur in another indexed row group on the creation day."""
import collections
import csv
import hashlib
import json
from pathlib import Path
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

out = Path(__file__).resolve().parent
root = out.parents[1] / 'formal/data-study/replication'
groups = collections.defaultdict(list)
for footer in sorted((root/'range-cache').glob('*/footer.bin')):
    raw = footer.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == json.loads(footer.with_suffix('.json').read_text())['sha256']
    metadata = pq.read_metadata(pa.BufferReader(b'PAR1' + raw))
    column = metadata.schema.names.index('pipeline_id')
    for index in range(metadata.num_row_groups):
        rg = metadata.row_group(index)
        bounds = rg.column(column).statistics
        assert bounds.null_count == 0 and bounds.has_min_max
        selected = footer.parent.name.endswith('_000') and index == 0
        groups[footer.parent.name[:10]].append((rg.num_rows, bounds.min, bounds.max, selected))
with (out/'footer.csv').open('w') as target:
    writer = csv.writer(target)
    writer.writerow('date groups source below pipelines kept earliest latest'.split())
    for path in sorted((root/'data/raw/gitlab-org-gitlab').glob('*.parquet')):
        table = pq.read_table(path, columns=['pipeline_id','pipeline_created_at'])
        ids = table[0].unique().to_pylist()
        ranges = groups[path.name[:10]]
        assert all(not low <= i <= high for i in ids for _, low, high, keep in ranges if not keep)
        times = pc.min_max(table[1]).as_py()
        writer.writerow([path.name[:10], len(ranges), sum(r[0] for r in ranges),
                         sum(r[0] for r in ranges if r[2] < min(ids)), len(ids), len(table),
                         times['min'], times['max']])
