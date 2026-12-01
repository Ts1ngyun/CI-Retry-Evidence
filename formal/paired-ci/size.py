"""Measure actual same-run sources and an exact recovery sidecar tied to the original XML."""
import csv
import gzip
import hashlib
import json
import statistics
import time
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET
from analyze import ROOT, load_checked, read_csv, write_csv


def benchmark(fn, data):
    times=[]
    for _ in range(7):
        start=time.perf_counter_ns()
        fn(data)
        times.append(time.perf_counter_ns()-start)
    return statistics.median(times)/1_000_000


def main():
    lookup=defaultdict(dict)
    for r in read_csv(ROOT/'case-ledger.csv'):
        if r['matched']=='True' and r['eligible']=='True':
            lookup[r['job']][r['project'],r['file'],r['title']]=r['ever']=='True' and r['last']=='False'
    rows=[]
    for meta in read_csv(ROOT/'matches.csv'):
        n=meta['job']
        xml=load_checked(n+'-junit.xml')
        rich=load_checked(n+'-results.json')
        ordered=[(su.attrib.get('hostname',''),case.attrib['classname'],case.attrib['name'])
                 for su in ET.fromstring(xml).findall('./testsuite') for case in su.findall('./testcase')]
        flags=[i for i,key in enumerate(ordered) if lookup[n].get(key)]
        packet=dict(format=1,base_sha256=hashlib.sha256(xml).hexdigest(),n=len(ordered),r=flags)
        side=gzip.compress(json.dumps(packet,separators=(',',':')).encode(),compresslevel=6,mtime=0)
        read=json.loads(gzip.decompress(side))
        assert read['base_sha256']==hashlib.sha256(xml).hexdigest() and read['n']==len(ordered)
        assert {ordered[i] for i in read['r']}=={key for key,val in lookup[n].items() if val}
        rows.append(dict(day=meta['day'],job=n,cases=len(ordered),r=len(flags),json_raw=len(rich),xml_raw=len(xml),
                         json_gzip=len(gzip.compress(rich,compresslevel=6,mtime=0)),xml_gzip=len(gzip.compress(xml,compresslevel=6,mtime=0)),
                         exact_sidecar_gzip=len(side),json_parse_ms=benchmark(json.loads,rich),xml_parse_ms=benchmark(ET.fromstring,xml)))
    write_csv('size.csv',rows)
    print({k:sum(r[k] for r in rows) for k in ('cases','r','json_gzip','xml_gzip','exact_sidecar_gzip')})

if __name__=='__main__':
    main()
