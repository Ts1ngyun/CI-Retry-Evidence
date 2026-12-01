"""Match experiment inputs to the frozen producer hashes or local GitLab projections."""
from hashlib import sha512
from pathlib import Path
import json
out=Path(__file__).resolve().parent
submission=out.parent
formal=submission.parent/'formal/data-study'
for root, manifest in [(formal,'sources.sha512'), (formal/'replication','sources.sha512'),(submission/'temporal','author.sha512')]:
    lookup={Path(rel):h for h,rel in (line.split() for line in (root/manifest).read_text().splitlines())}
    files=[f for f in (root/'data/raw').glob('*/*.parquet') if 'gitlab-org-gitlab' not in f.parts]
    for f in files:
        assert sha512(f.read_bytes()).hexdigest()==lookup[f.relative_to(root)]
    print(str(root.relative_to(submission.parent)),len(files))
root=formal/'replication'
for r in json.loads((root/'gitlab-projections.json').read_text()):
    assert sha512((root/'data/raw/gitlab-org-gitlab'/(r['day']+'_000.parquet')).read_bytes()).hexdigest()==r['sha512_projection']
print('10 GitLab projection hashes')
