"""Value-only solvers on sparse-easy, rerouting and internal-cut families."""
import argparse
import csv
import platform
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from cuts import solve
from crossed import diameter

HERE = Path(__file__).resolve().parent


def instance(family, copies):
    if family == "easy":
        # A 4-cycle; reaching the component bound certifies the first pass.
        base = [(0, 0, 3), (1, 0, 3), (0, 1, 3), (1, 1, 3)]
    elif family == "reroute":
        base = [(0, 0, 2), (1, 0, 2), (0, 1, 2)]
    elif family == "internal":
        base = [(0, 0, 2), (0, 1, 2), (1, 0, 1), (1, 2, 2), (2, 2, 2)]
    sizes, edges, counts = {}, {}, {}
    for g in range(copies):
        for i, j, n in base:
            i, j = (g, i), (g, j)
            sizes[i] = sizes.get(i, 0) + n
            counts[j] = 1
            edges[i, j] = n
    return sizes, dict.fromkeys(sizes, 1), edges, counts


def bench(cases, trials):
    result = []
    for case in cases:
        family, count, instances = case
        def diagnostic():
            return sum(solve(*a).width for a in instances)
        def baseline():
            return sum(diameter(*a) for a in instances)
        a = diagnostic()
        assert a == baseline()
        times = {"diagnostic": [], "baseline": []}
        for i in range(trials):
            order = (("diagnostic", diagnostic), ("baseline", baseline))
            for method, work in (order if i % 2 == 0 else reversed(order)):
                start = perf_counter()
                if work() != a:
                    raise ValueError("timed solver returned the wrong width")
                times[method].append((perf_counter() - start)*1000)
        result.append(dict(family=family, copies_or_pipelines=count, width=a,
                           diagnostic_ms=round(median(times["diagnostic"]), 3),
                           baseline_ms=round(median(times["baseline"]), 3), trials=trials))
    return result


def real_cases(data):
    import duckdb
    from datetime import date, timedelta
    from itertools import groupby
    from collections import Counter
    from production import WINDOWS
    db = duckdb.connect(config={"threads":"2"})
    for window in ("playwright", "gitlab_projection"):
        folder, start = WINDOWS[window]
        files = [str(data/folder/(str(date.fromisoformat(start)+timedelta(days=t))+".parquet"))
                 for t in range(2,10)]
        # All pipelines in the two panels. Batch by environment; one footer per job.
        records = db.execute("""select day,pipeline_id,env,job_id,count(*),
                  countif(eligible and not last_fail),countif(eligible and not last_fail and any_fail)
                  from read_parquet(?) group by all order by day,pipeline_id,env,job_id""", [files]).fetchall()
        instances = []
        for _, group in groupby(records, key=lambda row: row[:2]):
            n, p, r = Counter(), {}, Counter()
            for _, _, i, j, total, free, recovered in group:
                n[i] += total
                if free:
                    p[i, j] = free
                    r[j] += recovered
            instances.append((n, dict.fromkeys(n, 1), p, r))
        yield "observed_"+window, len(instances), instances
    db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=7)
    parser.add_argument("--data", type=Path, help="include the two entire observed panels")
    parser.add_argument("--output", type=Path, default=HERE/"benchmark.csv")
    args = parser.parse_args()
    if args.trials <= 0:
        parser.error("trials must be positive")
    cases = [(family, g, [instance(family,g)]) for family in ("easy","reroute","internal")
             for g in (8,32,128)]
    if args.data:
        cases.extend(real_cases(args.data))
    rows = bench(cases,args.trials)
    with args.output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(sys.version.split()[0], platform.platform(), platform.machine())
    for row in rows:
        print(row)
