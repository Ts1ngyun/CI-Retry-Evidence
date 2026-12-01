"""Check the four-block empirical distribution by multinomial multiplicities."""
import csv
import math
from fractions import Fraction
from itertools import product
from pathlib import Path

OUT=Path(__file__).resolve().parent
daily=list(csv.DictReader((OUT/'daily.csv').open()))
rows=list(csv.DictReader((OUT/'effects.csv').open()))
keys=('cohort','budget','a','b')
checked=0
for summary in rows:
    d=sorted((r for r in daily if all(r[k]==summary[k] for k in keys)),key=lambda r:r['day'])
    assert len(d)==8
    for target in ('ever','terminal','change'):
        den=[int(x['offered']) for x in d]
        num=[int(x['ever'])-int(x['terminal']) if target=='change' else int(x[target]) for x in d]
        counts={}
        for m in product(range(5),repeat=4):
            if sum(m)!=4: continue
            mass=math.factorial(4)//math.prod(math.factorial(i) for i in m)
            eff=Fraction(1000*sum(n*m[i//2] for i,n in enumerate(num)),sum(n*m[i//2] for i,n in enumerate(den)))
            counts[eff]=counts.get(eff,0)+mass
        assert sum(counts.values())==256
        cdf=0
        for eff,mass in sorted(counts.items()):
            for rank,label in [(7,'lo'),(250,'hi')]:
                if cdf<rank<=cdf+mass:
                    assert abs(float(eff)-float(summary[target+'_'+label]))<5.1e-9
                    checked+=1
            cdf+=mass
print(checked,'percentile endpoints independently checked against the multinomial distribution')
assert checked==270
