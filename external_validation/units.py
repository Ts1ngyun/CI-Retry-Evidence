"""Count distinct scored path identities within each project from a locally rebuilt panel."""
import argparse
from collections import Counter, defaultdict
import json
from portable import read_panel


def units(panel):
    seen=defaultdict(set)
    builds=Counter()
    for name, _, rows in read_panel(panel):
        builds[name]+=1
        if builds[name] <= 2:
            continue
        seen[name,'primary'].update(word>>3 for word in rows if word&4)
        seen[name,'broad'].update(word>>3 for word in rows)
    return {name:{target:len(seen[name,target]) for target in ('primary','broad')} for name in builds}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('panel')
    print(json.dumps(units(p.parse_args().panel),indent=2))
