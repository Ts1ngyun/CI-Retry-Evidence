"""Verify retained GitLab pipelines against metadata from every shard in the ten-day source window."""
from pathlib import Path
import json
import duckdb
ROOT=Path(__file__).resolve().parent
m=json.loads((ROOT/'gitlab-footer-index.json').read_text())
measure=[]
for row in json.loads((ROOT/'gitlab-projections.json').read_text()):
    day=row['day']
    project_path=ROOT/'data/raw/gitlab-org-gitlab'/(day+'_000.parquet')
    ids=sorted(x[0] for x in duckdb.execute('select distinct pipeline_id from read_parquet(?)',[str(project_path)]).fetchall())
    assert ids==sorted(row['pipeline_ids_complete'])
    for p in ids:
        for filename,v in m.items():
            for g in v['groups']:
                if Path(filename).name==project_path.name and g['rg']==0:
                    continue
                assert g['pmin'] is not None and not(g['pmin']<=p<=g['pmax']),(p,filename,g['rg'])
    day_m=[v for k,v in m.items() if Path(k).name.startswith(day)]
    measure.append(dict(day=day,source_files=len(day_m),source_rows=sum(g['rows'] for v in day_m for g in v['groups']),
                        selected_rg_rows=row['source_rg_rows'],retained_rows=row['contained_rows'],retained_pipelines=len(ids)))
(ROOT/'gitlab-coverage.json').write_text(json.dumps(measure,indent=2)+'\n')
print('All retained pipeline IDs excluded by the min/max ranges of every other row group in the ten-day manifest.')
