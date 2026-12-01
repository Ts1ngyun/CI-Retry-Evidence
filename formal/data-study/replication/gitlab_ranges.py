"""Project a frozen subset from TUM's GitLab Parquet files without fetching the whole corpus."""
import hashlib, json, os, re, struct, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parent
CACHE=ROOT/'range-cache'
BASE='https://dataserv.ub.tum.de/public.php/dav/files/m1836976/'
COLS=('test_case_name','test_case_environment','retry_count','generic_result','job_id','pipeline_id',
      'pipeline_created_at','pipeline_duration','pipeline_commit_sha')
SOURCES=[line.split()[1][2:] for line in (ROOT/'gitlab-sources.sha512').read_text().splitlines()]
def ranged(remote, bounds, dest, expected_etag=None):
    dest.parent.mkdir(parents=True,exist_ok=True)
    sidecar=dest.with_suffix('.json')
    prior_digest=None
    if sidecar.exists():
        meta=json.loads(sidecar.read_text())
        if meta['remote']!=remote or meta['range']!=bounds:
            raise ValueError(f'Cached parameter mismatch for {remote} {bounds}')
        if expected_etag and meta['etag']!=expected_etag:
            raise ValueError(f'Pinned ETag mismatch for {remote} {bounds}')
        expected_etag=meta['etag']
        prior_digest=meta['sha256']
        if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest()==prior_digest:
            return meta
        print('Repairing pinned range',remote,bounds,flush=True)
    header=dest.with_suffix('.headers')
    tmp=dest.with_suffix('.part')
    cmd=['curl','-fsSL','--retry','1','--retry-all-errors','--max-time','480','--max-filesize','12000000',
         '-D',str(header),'-o',str(tmp),'-H','Range: bytes='+bounds]
    if expected_etag:
        cmd+=['-H','If-Match: '+expected_etag]
    subprocess.run(cmd+[BASE+remote],check=True)
    head=header.read_text()
    rg=re.findall(r'(?im)^content-range: bytes (\d+)-(\d+)/(\d+)',head)
    etags=re.findall(r'(?im)^etag: (.+)$',head)
    assert rg and etags,(remote,head[:200])
    start,end,size=map(int,rg[-1])
    assert tmp.stat().st_size==end-start+1 and (bounds.startswith('-') or (start,end)==tuple(map(int,bounds.split('-'))))
    tag=etags[-1].strip()
    assert not expected_etag or tag==expected_etag
    meta=dict(remote=remote,range=bounds,start=start,end=end,size=size,etag=tag,sha256=hashlib.sha256(tmp.read_bytes()).hexdigest())
    if prior_digest and meta['sha256']!=prior_digest:
        raise ValueError(f'Refetched bytes fail pinned SHA-256 for {remote} {bounds}')
    os.replace(tmp,dest)
    meta_tmp=dest.with_suffix('.json.part')
    meta_tmp.write_text(json.dumps(meta))
    os.replace(meta_tmp,sidecar)
    header.unlink()
    return meta

def directory(remote):
    return CACHE/Path(remote).stem

def footer(remote):
    path=directory(remote)/'footer.bin'
    meta=ranged(remote,'-65536',path)
    b=path.read_bytes()
    assert b[-4:]==b'PAR1' and int.from_bytes(b[-8:-4],'little')+8<=len(b)
    md=pq.read_metadata(pa.BufferReader(b'PAR1'+b))
    parts=[]
    for i in range(md.num_row_groups):
        group=md.row_group(i)
        cols={group.column(j).path_in_schema:group.column(j) for j in range(group.num_columns)}
        ps=cols['pipeline_id'].statistics
        js=cols['job_id'].statistics
        parts.append(dict(rg=i,rows=group.num_rows,pmin=ps.min if ps and ps.has_min_max else None,
                          pmax=ps.max if ps and ps.has_min_max else None,jmin=js.min if js and js.has_min_max else None,
                          jmax=js.max if js and js.has_min_max else None))
    return dict(meta=meta,groups=parts)

def ranges_for(remote):
    base=directory(remote)
    md=pq.read_metadata(pa.BufferReader(b'PAR1'+(base/'footer.bin').read_bytes()))
    group=md.row_group(0)
    chunks=[]
    for j in range(group.num_columns):
        c=group.column(j)
        if c.path_in_schema not in COLS: continue
        start=c.dictionary_page_offset if c.has_dictionary_page else c.data_page_offset
        end=start+c.total_compressed_size-1
        if chunks and start-chunks[-1][1]<4096:
            chunks[-1]=(chunks[-1][0],end)
        else:
            chunks.append((start,end))
    # Bound restart cost on slow links; each chunk is independently ETag-checked.
    size=1_000_000
    return [(pos,min(pos+size-1,end)) for start,end in chunks for pos in range(start,end+1,size)]

def project(pair, manifests):
    remote,parts=pair
    local=directory(remote)
    etag=parts['meta']['etag']
    with tempfile.NamedTemporaryFile() as tmp:
        tmp.seek(0);tmp.write(b'PAR1')
        for i,(start,end) in enumerate(ranges_for(remote)):
            dest=local/f'chunk{i}.bin'
            ranged(remote,f'{start}-{end}',dest,etag)
            tmp.seek(start);tmp.write(dest.read_bytes())
        tmp.seek(parts['meta']['start']);tmp.write((local/'footer.bin').read_bytes());tmp.flush()
        table=pq.ParquetFile(tmp.name).read_row_group(0,columns=COLS)
    day=Path(remote).name[:10]
    # Conservative proof: no other row group on that day can contain the included pipeline ID.
    # A pipeline stem may spill into a later file, so assess all source files that day.
    other=[g for r,m in manifests.items() if Path(r).name.startswith(day)
           for g in m['groups'] if r!=remote or g['rg']!=0]
    ids=pc.unique(table['pipeline_id']).to_pylist()
    safe=[p for p in ids if p is not None and all(g['pmin'] is not None and not(g['pmin']<=p<=g['pmax']) for g in other)]
    table=table.filter(pc.is_in(table['pipeline_id'],pa.array(safe,type=table['pipeline_id'].type)))
    table=table.append_column('duration',pa.nulls(table.num_rows,type=pa.float64()))
    dest=ROOT/'data/raw/gitlab-org-gitlab'/Path(remote).name
    dest.parent.mkdir(parents=True,exist_ok=True)
    tmp=dest.with_suffix('.part')
    pq.write_table(table,tmp,compression='zstd')
    os.replace(tmp,dest)
    return dict(day=day,source_rg_rows=parts['groups'][0]['rows'],contained_rows=table.num_rows,
                pipeline_ids_all=ids,pipeline_ids_complete=safe,
                sha512_projection=hashlib.sha512(dest.read_bytes()).hexdigest())

def main():
    with ThreadPoolExecutor(2) as pool:
        manifests=dict(zip(SOURCES,pool.map(footer,SOURCES)))
    (ROOT/'gitlab-footer-index.json').write_text(json.dumps(manifests,indent=2))
    selected=[p for p in SOURCES if p.endswith('_000.parquet')]
    volume=sum(m['meta']['end']-m['meta']['start']+1 for m in manifests.values())+sum(b-a+1 for p in selected for a,b in ranges_for(p))
    print('source bytes',sum(m['meta']['size'] for m in manifests.values()),'projected transfer bytes',volume,flush=True)
    assert volume<=100_000_000,volume
    with ThreadPoolExecutor(2) as pool:
        log=list(pool.map(lambda p: project((p,manifests[p]),manifests),selected))
    (ROOT/'gitlab-projections.json').write_text(json.dumps(log,indent=2))
    print('complete pipeline counts',[(r['day'],len(r['pipeline_ids_complete'])) for r in log],flush=True)
if __name__=='__main__':
    main()
