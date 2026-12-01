"""20 scored nightly jobs. Print sizes or timing from originals; ledger from sufficient statistics."""
import argparse
import csv
from collections import defaultdict
import gzip
import hashlib
import json
import platform
import sys
import zlib
from pathlib import Path
from statistics import median
from time import process_time_ns
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
PAIR = HERE.parents[1] / 'formal/paired-ci'
FIELDS = ('terminal', 'presence', 'count', 'indices')


def packed(raw):
    return gzip.compress(raw, compresslevel=6, mtime=0)


def read(name):
    return json.loads((HERE / name).read_bytes())


def sizes(raw):
    return {'raw': len(raw), 'gzip': len(packed(raw))}


def xml_order(blob):
    return [(suite.attrib['hostname'], case.attrib['classname'], case.attrib['name'])
            for suite in ET.fromstring(blob).findall('./testsuite') for case in suite.findall('./testcase')]


def aligned(xml, rich):
    from analyze import json_tests
    rows = {}
    for suite in json.loads(rich)['suites']:
        for key, test in json_tests(suite):
            assert key not in rows
            rows[key] = tuple(r['status'] for r in test['results'])
    order = xml_order(xml)
    assert len(order) == len(set(order)) == len(rows) and set(order) == rows.keys()
    return [rows[k] for k in order]


def packet(xml, chains, field):
    recovered = (i for i, sequence in enumerate(chains)
                 if sequence[-1] not in ('failed','timedOut')
                 and any(s in ('failed','timedOut') for s in sequence))
    if field == 'presence':
        value = int(next(recovered, None) is not None)
    elif field == 'count':
        value = sum(1 for _ in recovered)
    else:
        value = list(recovered)
    data = dict(format=1, base_sha256=hashlib.sha256(xml).hexdigest(), n=len(chains), r=value)
    return json.dumps(data, separators=(',', ':')).encode()


def policy_tables(ids, pairs):
    # One mask per XML row, ordered by (budget, rule); each bit is a selection.
    groups = defaultdict(list)
    with (PAIR/'xml-decisions.csv').open() as src:
        for r in csv.DictReader(src):
            if r['job'] in ids:
                groups[r['job'],r['project']].append(r)
    masks = defaultdict(int)
    for (job, project), batch in groups.items():
        for policy, rule in enumerate(('rate','recent','hash')):
            ordered = sorted(batch,key=lambda r:(0 if rule=='hash' else -float(r[rule]),r['tie']))
            for q, budget in enumerate((10,25,50)):
                for r in ordered[:(budget*len(batch)+99)//100]:
                    masks[job,project,r['file'],r['title']] |= 1 << (3*q+policy)
    result = []
    for job,(xml,_) in zip(ids,pairs):
        ordered = xml_order(xml)
        assert len(ordered)==sum(len(batch) for (j,_),batch in groups.items() if j==job)
        doc = dict(format=1,base_sha256=hashlib.sha256(xml).hexdigest(),
                   selection_masks=[masks[(job,*row)] for row in ordered])
        result.append(json.dumps(doc,separators=(',', ':')).encode())
    return result


def measure(mode):
    sys.path.insert(0, str(PAIR))
    from analyze import load_checked
    ids = sorted(read('counts.json'))
    pairs = [(load_checked(j+'-junit.xml'), load_checked(j+'-results.json')) for j in ids]
    tables = policy_tables(ids, pairs)
    ordered = [aligned(*p) for p in pairs]
    packets = {field: [packet(x, rows, field) for (x, _), rows in zip(pairs, ordered)]
               for field in FIELDS[1:]}
    assert [json.loads(b)['r'] for b in packets['count']] == [read('counts.json')[j] for j in ids]
    for p, c, i in zip(packets['presence'], packets['count'], packets['indices']):
        assert json.loads(p)['r'] == bool(json.loads(c)['r'])
        assert json.loads(c)['r'] == len(json.loads(i)['r'])
    cells = read('fields.json')['grid']
    terminal = {j: [any(x.tag in ('failure','error') for x in case) for suite in ET.fromstring(xml)
                    for case in suite.findall('./testcase')] for j,(xml,_) in zip(ids,pairs)}
    masks = {j: json.loads(blob)['selection_masks'] for j,blob in zip(ids,tables)}
    recovered = {j: set(json.loads(blob)['r']) for j,blob in zip(ids,packets['indices'])}
    rules = ('rate','recent','hash')
    for cell in (c for c in cells if c['field']=='indices'):
        bits = [3*(10,25,50).index(cell['budget'])+rules.index(rule) for rule in cell['pair'].split('-')]
        for job in cell['jobs']:
            j = job['id']
            delta = sum(((mask >> bits[0]) & 1) - ((mask >> bits[1]) & 1)
                        for i,mask in enumerate(masks[j]) if terminal[j][i] or i in recovered[j])
            assert delta == job['d']
    if mode == 'sizes':
        return {job: {'xml': sizes(x), 'rich': sizes(y), 'selection_table': sizes(tables[n]),
                      'terminal': {'raw': 0, 'gzip': 0},
                      **{f: sizes(packets[f][n]) for f in FIELDS[1:]}}
                for n, (job, (x,y)) in enumerate(zip(ids,pairs))}
    def bench(fn):
        fn()
        samples = []
        for _ in range(11):
            start = process_time_ns()
            fn()
            samples.append((process_time_ns()-start)/1e6)
        return round(median(samples), 3)

    archive = [(packed(x), packed(y)) for x, y in pairs]
    def offline(field):
        for x, y in archive:
            xml, rich = gzip.decompress(x), gzip.decompress(y)
            packed(packet(xml, aligned(xml,rich), field))

    compressed_tables = [packed(t) for t in tables]
    def read_base_and_side(sidecars):
        for (x,_), side, table in zip(archive, sidecars, compressed_tables):
            xml = gzip.decompress(x)
            n = len(xml_order(xml))
            table_doc = json.loads(gzip.decompress(table))
            digest = hashlib.sha256(xml).hexdigest()
            assert table_doc['base_sha256'] == digest and len(table_doc['selection_masks']) == n
            if side:
                doc = json.loads(gzip.decompress(side))
                assert doc['base_sha256'] == digest and doc['n'] == n

    timings = {}
    for field in FIELDS:
        sidecars = [packed(b) for b in packets[field]] if field != 'terminal' else [None]*len(ids)
        cells_field = [c for c in cells if c['field']==field]
        primary, = (c for c in cells_field if (c['budget'],c['pair'])==(25,'rate-recent'))
        def decode_rich(jobs):
            for j in jobs:
                json.loads(gzip.decompress(archive[ids.index(j)][1]))
        union = sorted({j for c in cells_field for j in c['required']})
        timings[field] = {
            'primary_decode_rich_ms': bench(lambda: decode_rich(primary['required'])) if primary['required'] else 0,
            'nine_union_decode_rich_ms': bench(lambda: decode_rich(union)) if union else 0,
            'producer_incremental_ms': 0 if field == 'terminal' else bench(
                lambda: [packed(packet(x, rows, field)) for (x,_),rows in zip(pairs,ordered)]),
            'offline_backfill_ms': 0 if field == 'terminal' else bench(lambda: offline(field)),
            'query_read_xml_table_and_validate_metadata_ms': bench(lambda: read_base_and_side(sidecars))}
    return dict(python=platform.python_version(), system=platform.system(), machine=platform.machine(),
                zlib=zlib.ZLIB_RUNTIME_VERSION, clock='process_time_ns', measured_runs=11, warmups=1,
                fields=timings)


def ledger():
    data = read('cost-sizes.json')
    cells = read('fields.json')['grid']
    ids = set(data)
    rows = []
    for field in FIELDS:
        queries = [c for c in cells if c['field']==field]
        assert len(queries)==9 and all({j['id'] for j in c['jobs']}==ids for c in queries)
        single, = (c for c in queries if (c['budget'],c['pair'])==(25,'rate-recent'))
        groups = [set(c['required']) for c in queries]
        for unit in ('raw','gzip'):
            def size(key, group=ids):
                return sum(data[j][key][unit] for j in group)
            base, table, side, rich = (size(key) for key in ('xml','selection_table',field,'rich'))
            for execution,sets,repeats in [('single',[set(single['required'])],1),
                                           ('nine_shared',[set.union(*groups)],1),
                                           ('nine_cold',groups,9)]:
                query_rich = sum(size('rich',s) for s in sets)
                query_base, query_side = repeats*base, repeats*side
                for creation in ('producer','backfill'):
                    scan = creation=='backfill' and field!='terminal'
                    backfill_read = (base+rich) if scan else 0
                    query_table = repeats*table
                    query_read = query_base + query_table + query_side + query_rich
                    rows.append(dict(field=field, unit=unit, queries=execution, creation=creation,
                                     selection_table_write=table, selection_table_retained=table,
                                     base_original_write=base, rich_original_write=rich,
                                     metadata_write=side, base_retained=base, metadata_retained=side,
                                     rich_inventory=rich, backfill_base_read=base if scan else 0,
                                     backfill_rich_read=rich if scan else 0,
                                     query_base_read=query_base, query_table_read=query_table, query_metadata_read=query_side,
                                     query_rich_opens=sum(map(len,sets)), query_rich_read=query_rich,
                                     total_read=backfill_read+query_read,
                                     total_write=base+table+rich+side))
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('sizes','ledger','timing'))
    mode = parser.parse_args().mode
    print(json.dumps(ledger() if mode=='ledger' else measure(mode), indent=2))
