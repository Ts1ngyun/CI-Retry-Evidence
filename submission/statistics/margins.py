"""Describe sign reversals at prespecified and explicitly post-hoc margins."""
import csv
import json
from fractions import Fraction
from pathlib import Path
HERE=Path(__file__).resolve().parent

def read(p):
    with p.open() as f:
        return list(csv.DictReader(f))

def main():
    base=[(r['cohort'],r['day'],int(r['offered']),int(r['terminal']),int(r['ever'])) for r in read(HERE/'daily.csv')
          if (r['budget'],r['a'],r['b'])==('25','rate','last')]
    extra=[(r['window'],r['day'],int(r['offered']),int(r['terminal']),int(r['ever'])) for r in read(HERE.parent/'temporal/days.csv')]
    limits=read(HERE/'opportunity.csv')
    assert len(limits)==95
    rows=[]
    for section,source in [('initial',base),('extension',extra)]:
        for margin in ['0.01','0.05','0.1','0.5','1']:
            t=Fraction(margin)
            opp=0; actual=0
            for cohort,d,n,f,e in source:
                x,=[r for r in limits if r['day']==d and int(r['offered'])==n and (r['window']==cohort or r['window'].split('-',1)[-1]==cohort[:-8])]
                needed=-(-n*t.numerator//(1000*t.denominator))
                opp+=int(x['max_terminal_difference'])>=needed and int(x['max_recovery_difference'])>=2*needed
                actual+=f*e<0 and min(abs(f),abs(e))>=needed
            rows.append(dict(set=section,days=len(source),margin_per_1000=margin,not_ruled_out=opp,observed=actual))
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
