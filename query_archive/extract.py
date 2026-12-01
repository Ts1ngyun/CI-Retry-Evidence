"""Acquire input facts from an extracted private package or a completed public nightly replay."""
import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
from math import comb
import json
from pathlib import Path
import struct
import sys
import zlib
from xml.etree import ElementTree as ET
from study import answers,bits

def extract(root,capture=None, *, skip_zero=False):
    pair=root/'formal/paired-ci'
    cost=root/'submission/audit-cost'
    mod=importlib.util.spec_from_file_location('cost_model', cost/'cost-ledger.py')
    ledger=importlib.util.module_from_spec(mod)
    mod.loader.exec_module(ledger)
    ids=sorted(json.loads((cost/'counts.json').read_text()))
    sys.path.insert(0,str(pair))
    from analyze import load_checked
    inputs=[(load_checked(j+'-junit.xml'),load_checked(j+'-results.json')) for j in ids]
    tables=ledger.policy_tables(ids,inputs)
    records=[]
    totals=Counter()
    for job,(xml,rich),table in zip(ids,inputs,tables):
        chains=ledger.aligned(xml,rich)
        masks=json.loads(table)['selection_masks']
        rows=[c for suite in ET.fromstring(xml) for c in suite.findall('./testcase')]
        groups=Counter()
        fixed=[0]*6
        actual=[0]*6
        free=[]
        positions=[]
        n=0
        for row,mask,chain in zip(rows,masks,chains,strict=True):
            w=tuple(((mask>>(3*q+p))&1)-((mask>>(3*q+2))&1) for q in range(3) for p in (0,1))
            if any(c.tag in ('failure','error') for c in row):
                fixed=[a+b for a,b in zip(fixed,w)]
                continue
            if skip_zero and row.find("./skipped") is not None:
                if any(v in ("failed","timedOut") for v in chain):
                    raise ValueError("observed earlier failure contradicts skip-zero sensitivity")
                continue
            free.append(w)
            groups[w]+=1
            if any(v in ('failed','timedOut') for v in chain):
                actual=[a+b for a,b in zip(actual,w)]
                positions.append(n)
            n+=1
        r=len(positions)
        if capture is not None:capture.append((free,positions))
        assert r==json.loads((cost/"counts.json").read_text())[job]
        records.append(dict(job=job,r=r,groups=[[list(v),k] for v,k in sorted(groups.items())],
                            fixed=fixed,answer=actual))
        space=answers(groups,r,6)
        ordinals=[sorted({v[i] for v in space}) for i in range(6)]
        ranks=[(bits(len(s)),s.index(actual[i])) for i,s in enumerate(ordinals)]
        coord=0
        for width,rank in ranks:coord=(coord<<width)|rank
        # Format, mode, count, and two hashes; both common bases supplied to every decoder.
        header=struct.pack('>BI',1,r)+sha256(xml).digest()+sha256(table).digest()
        codings=[('identity',bits(comb(n,r)),sum(comb(v,i+1) for i,v in enumerate(positions))),
                 ('joint',bits(len(space)),space.index(tuple(actual))),
                 ('coordinate',sum(k for k,v in ranks),coord)]
        for mode,(name,width,integer) in enumerate(codings):
            payload=integer.to_bytes((width+7)//8,'big')
            packet=header+bytes([mode])+payload
            totals[name+'_payload']+=len(payload)
            totals[name+'_raw']+=len(packet)
            totals[name+'_zlib6']+=len(zlib.compress(packet,6))
    return records,dict(totals)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--skip-zero',action='store_true',help='conditional sensitivity fixing structural skips to zero')
    args=parser.parse_args()
    facts,sizes=extract(args.root.resolve(),skip_zero=args.skip_zero)
    args.output.mkdir(parents=True,exist_ok=True)
    for name,obj in [('histograms',facts),('packet_sizes',sizes)]:
        (args.output/(name+'.json')).write_text(json.dumps(obj,indent=1)+'\n')
