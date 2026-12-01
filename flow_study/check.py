"""Independent enumeration and primal/dual certificate checks. Python 3.10+."""
from collections import Counter
from itertools import combinations, product
import json
from pathlib import Path
from random import Random
from cuts import solve, cut_cost
from crossed import capacity_model, diameter
from crossed_reference import reference


def subsets(keys):
    keys = tuple(keys)
    return (set(s) for k in range(len(keys)+1) for s in combinations(keys, k))


def inspect(batch, cell, k, r, brute=False):
    sizes = {i: batch.count(i) for i in k}
    edges = Counter((i, j) for i, j in zip(batch, cell) if j is not None)
    a, b = capacity_model(sizes, k, edges, r)
    result = solve(sizes, k, edges, r, certificate=True)
    h, z = result.width, result.flow
    assert result.greedy <= h <= result.local <= result.component <= result.endpoint
    assert all(0 <= v <= edges[pair] for pair, v in z.items())
    assert all(sum(z.get((i, j), 0) for j in a) <= b[i] for i in b)
    assert all(sum(z.get((i, j), 0) for i in b) <= a[j] for j in a)
    assert h == sum(z.values()) == cut_cost(a, b, edges, result.cells, result.batches)
    assert h == diameter(sizes, k, edges, r)
    if brute:
        assert h == reference(batch, cell, k, r)
    # One-sided cut minimization, both choices of the side to saturate.
    left_deficit = max(sum(a[j] for j in s)
                       - sum(min(b[i], sum(edges[i, j] for j in s)) for i in b)
                       for s in subsets(a))
    right_deficit = max(sum(b[i] for i in s)
                        - sum(min(a[j], sum(edges[i, j] for i in s)) for j in a)
                        for s in subsets(b))
    assert h == sum(a.values()) - left_deficit == sum(b.values()) - right_deficit
    return result


def check_archive(path):
    data = json.loads(path.read_text())
    for e in data.values():
        a, b = e["left"], e["right"]
        capacities = {(i, j): cap for i, j, cap, f in e["edges"]}
        x = {(i, j): f for i, j, cap, f in e["edges"]}
        assert len(x) == len(e["edges"])
        assert all(0 <= f <= capacities[i, j] for (i, j), f in x.items())
        assert all(sum(f for (i, jj), f in x.items() if jj == j) <= cap for j, cap in enumerate(a))
        assert all(sum(f for (ii, j), f in x.items() if ii == i) <= cap for i, cap in enumerate(b))
        assert sum(x.values()) == e["width"] == cut_cost(dict(enumerate(a)), dict(enumerate(b)),
                capacities, set(e["cut_cells"]), set(e["cut_batches"]))
        assert e["width"] < e["endpoint"] == min(sum(a), sum(b))
    return len(data)


def run():
    checked = random_checked = 0
    for n in range(5):
        bs = [h % 2 for h in range(n)]
        for js in product((None, 0, 1), repeat=n):
            batch_counts, cell_counts = Counter(bs), Counter(j for j in js if j is not None)
            for ks in product(*(range(v+1) for v in batch_counts.values())):
                for rs in product(*(range(v+1) for v in cell_counts.values())):
                    inspect(bs, js, dict(zip(batch_counts, ks)), dict(zip(cell_counts, rs)), brute=True)
                    checked += 1
    rng = Random(87021)
    greedy_failures = local_gaps = 0
    for _ in range(2500):
        n = rng.randint(0, 24)
        bs = [rng.randrange(4) for _ in range(n)]
        js = [rng.choice((None, 0, 1, 2, 3)) for _ in range(n)]
        k = {i: rng.randint(0, bs.count(i)) for i in range(4)}
        r = {j: rng.randint(0, js.count(j)) for j in range(4)}
        result = inspect(bs, js, k, r)
        greedy_failures += result.greedy < result.width
        local_gaps += result.local > result.width
        random_checked += 1
    # Nine-row fully active connected obstruction from the previous paper.
    hard = inspect([0]*4+[1]*3+[2]*2, list("XXYYXZZZZ"),
                   {0: 1, 1: 1, 2: 1}, dict.fromkeys("XYZ", 1), brute=True)
    assert (hard.width, hard.local, hard.component, hard.endpoint) == (5, 6, 6, 6)
    # The edge order initially blocks the second cell; reaching capacity requires rerouting.
    reroute = inspect([0,0,1,1,0,0], list("aaaabb"), {0:1,1:1}, {"a":1,"b":1}, brute=True)
    assert reroute.greedy == 2 and reroute.width == 4 and reroute.augmentations == 1
    here = Path(__file__).resolve().parent
    archives = sum(check_archive(here / f) for f in ("cuts.json", "files-cuts.json"))
    print(f"PASS {checked} exhaustive row instances; {random_checked} random instances")
    print(f"Random instances: {greedy_failures} suboptimal greedy flows, {local_gaps} strict local cuts")
    print(f"PASS two explicit regressions and {archives} archived real flow/cut certificates")


if __name__ == "__main__":
    run()
