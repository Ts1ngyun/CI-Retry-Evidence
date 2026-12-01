"""Compare several file orders at a common observability level and cost unit."""
import argparse
from fractions import Fraction
import json
from pathlib import Path


def analyze(rows):
    stages = {}
    for name in ('base','presence','count','indices'):
        cells = [r for r in rows if r['field'] == name]
        base = sum(row['base'][0] for row in cells)
        # The fully opened score is strictly positive on this panel.
        assert sum(row['opened'][0] for row in cells) > 0
        active = [r for r in cells if r['base'][0] < r['base'][1]]
        def width(r):
            return r['base'][1]-r['base'][0]
        def gain(r):
            return r['opened'][0]-r['base'][0]
        orderings = {
            'chronological_id':lambda r:int(r['job']),
            'cheapest':lambda r:r['rich_bytes'],
            'width':lambda r:-width(r),
            'width_per_byte':lambda r:-Fraction(width(r),r['rich_bytes']),
        }
        record = {}
        for mode,key in orderings.items():
            lower,spent,files=base,0,0
            for row in sorted(active,key=lambda r:(key(r),r['job'])):
                if lower>0:
                    break
                lower += gain(row)
                spent += row['rich_bytes']
                files += 1
            assert lower>0
            record[mode]=dict(files=files,rich_bytes=spent)
        # Full-information positive certificate, with unresolved bits still allowed
        # even after a file is opened. Known final outcomes are used only here.
        target=max(0,1-base)
        best={0:0}
        for row in active:
            for old,cost in list(best.items()):
                g=min(target,old+gain(row))
                new=cost+row['rich_bytes']
                if g not in best or new<best[g]:
                    best[g]=new
        record['hindsight_bytes']=best[target]
        stages[name]=record
    return stages


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--paired',type=Path,help='reconstruct cells from paired raw files')
    parser.add_argument('--output',type=Path,help='write a new snapshot to this path')
    args=parser.parse_args()
    source=Path(__file__).with_name('order-comparison.json')
    if args.paired:
        from panel_check import verify
        cells=[]
        verify(args.paired,cost_cells=cells)
        result=dict(cells=cells,orders=analyze(cells))
        if args.output:
            args.output.write_text(json.dumps(result,indent=2)+'\n')
        elif result != json.loads(source.read_text()):
            raise ValueError('raw order comparison differs from snapshot')
    else:
        result=json.loads(source.read_text())
        assert analyze(result['cells'])==result['orders']
    print(json.dumps(result['orders'],indent=2))
