"""Exhaust the row-level list pairs, independently of any flow implementation."""
import csv
from collections import Counter
from itertools import combinations, combinations_with_replacement, product
from pathlib import Path
from model import capacity, maximum

HERE = Path(__file__).resolve().parent


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def vectors(counts, budget):
    labels = [s for s, n in enumerate(counts) for _ in range(n)]
    totals = {tuple(tuple(xs).count(s) for s in range(3)) for xs in combinations(labels, budget)}
    return {tuple(x-y for x,y in zip(a,b)) for a,b in product(totals, repeat=2)}


def check_region(batches, truth):
    t,r,o = map(sum,zip(*(capacity(*b) for b in batches)))
    model = {(x,y,-x-y) for x in range(-t,t+1) for y in range(-r,r+1) if abs(x+y)<=o}
    assert truth == model, batches
    assert max(min(x,z) for x,_,z in truth) == maximum(batches), batches


def main():
    single, small = {}, {}
    for n in range(7):
        for labels in combinations_with_replacement(range(3), n):
            counts = tuple(labels.count(s) for s in range(3))
            for k in range(n+1):
                b = counts,k
                single[b] = vectors(*b)
                check_region([b],single[b])
                if n <= 4:
                    small[b] = single[b]
    pairs = 0
    for a,b in combinations_with_replacement(small,2):
        truth = {add(x,y) for x,y in product(small[a],small[b])}
        check_region([a,b],truth)
        pairs += 1
    rows = list(csv.DictReader((HERE/'days.csv').open()))
    old = list(csv.DictReader((HERE.parent/'submission/statistics/opportunity.csv').open()))
    assert len(rows) == 285 and len(old) == 95
    # Names in the private source ledgers include initial/replication metadata.
    fingerprint = lambda d: (d['day'],int(d['offered']),int(d['capacity_terminal']),int(d['capacity_recovered']))
    assert Counter(fingerprint(d) for d in rows if d['budget']=='25') == Counter(
        (d['day'],int(d['offered']),int(d['max_terminal_difference']),int(d['max_recovery_difference'])) for d in old)
    for b in ('10','25','50'):
        selected=[d for d in rows if d['budget']==b]
        assert len(selected)==95
        for d in selected:
            t,r,o = (int(d[k]) for k in ('capacity_terminal','capacity_recovered','capacity_other'))
            assert min(t,r//2,o)==int(d['max_two_sided_margin'])
        result=[sum(100000*int(d['max_two_sided_margin'])>=m*int(d['offered']) for d in selected) for m in (1,5,10,50,100)]
        assert result == [76,51,35,4,0]
    print(f'{len(single)} single-batch and {pairs} two-batch configurations; all integer triples and all 285 day-budget rows verified.')


if __name__ == '__main__':
    main()
