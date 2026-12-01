"""Compare every two-of-three fixed basis per budget under the same coordinate code."""
from itertools import product
from math import prod
from pathlib import Path
import json
from study import answers, bits, contrast

HERE=Path(__file__).resolve().parent


def compare(jobs):
    spaces=[answers({tuple(w):n for w,n in j['groups']},j['r'],6) for j in jobs]
    widths=[[[bits(len({contrast(v,b)[i] for v in space})) for i in range(3)] for b in range(3)] for space in spaces]
    results=[]
    for omit in product(range(3), repeat=3):
        sizes=[sum(x for b,group in enumerate(row) for i,x in enumerate(group) if i!=omit[b]) for row in widths]
        results.append(dict(omitted=omit,bits=sum(sizes),bytes=sum((i+7)//8 for i in sizes)))
    return dict(key=['rate-recent','rate-hash','recent-hash'],whole_panel_joint_bits=bits(prod(len(s) for s in spaces)),bases=results)


if __name__=='__main__':
    print(json.dumps(compare(json.loads((HERE/'histograms.json').read_text())),indent=2))
