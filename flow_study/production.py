"""Analyze four pipeline-level summaries using previously rebuilt policy ledgers."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, timedelta
from itertools import groupby
import json
from pathlib import Path

import duckdb
from cuts import solve

HERE = Path(__file__).resolve().parent
WINDOWS = {
    "teamscale": ("ledger/cqse-teamscale", "2024-02-01"),
    "playwright": ("ledger/microsoft-playwright", "2024-08-01"),
    "teamscale_later": ("replication/ledger/cqse-teamscale", "2024-03-10"),
    "playwright_later": ("replication/ledger/microsoft-playwright", "2024-09-10"),
    "gitlab_projection": ("replication/ledger/gitlab-org-gitlab", "2024-08-01"),
}
DESIGNS = {
    "job_env__test": ("(job_id,env)", "test"),
    "job_env__env": ("(job_id,env)", "env"),
    "env__job": ("env", "job_id"),
    "job__env": ("job_id", "env"),
}
BUDGETS = ("one", "10pct", "25pct", "50pct")


def anonymous_certificate(sizes, budgets, positions, counts, result):
    """An integer flow/min-cut pair with all original positive terminal capacities."""
    from crossed import capacity_model
    left, right = capacity_model(sizes, budgets, positions, counts)
    js = {j: idx for idx, j in enumerate(j for j in left if left[j])}
    bs = {i: idx for idx, i in enumerate(i for i in right if right[i])}
    return dict(left=[left[j] for j in js], right=[right[i] for i in bs],
                endpoint=result.endpoint, component=result.component, local=result.local,
                width=result.width, edges=[[bs[i], js[j], p, result.flow.get((i,j),0)]
                                           for (i,j),p in positions.items() if j in js and i in bs],
                cut_cells=[js[j] for j in js if j in result.cells],
                cut_batches=[bs[i] for i in bs if i in result.batches])


def rank_case(case):
    return (case["width"] == case["local"], case["width"] == case["component"],
            len(case["edges"]), len(case["left"]) + len(case["right"]))


def analyze(data, output, file_panels=False):
    panels, cases = [], {}
    db = duckdb.connect(config={"threads": "2"})
    for window, (folder, start) in WINDOWS.items():
        if file_panels and "playwright" not in window:
            continue
        dates = [date.fromisoformat(start) + timedelta(days=i) for i in range(2, 10)]
        files = [str(data / folder / (str(d) + ".parquet")) for d in dates]
        designs = dict(DESIGNS)
        source = "read_parquet(?)"
        parameters = [files]
        grouping = "day,pipeline_id"
        if file_panels:
            designs.update(test__job=("test", "job_id"), test__env=("test", "env"))
            raw_folder = data / folder.replace("ledger/", "data/raw/")
            raw_files = [str(raw_folder / (str(d) + "_000.parquet")) for d in dates]
            # The public upstream report specifies this field. Ensure the name -> file
            # map is total and single-valued before joining it to the rebuilt ledger.
            db.execute("""create or replace temp table source_files as
                    select test_case_name test, min(json_extract_string(metadata,'$.test_file_path')) file,
                           count(distinct json_extract_string(metadata,'$.test_file_path')) paths,
                           countif(json_extract_string(metadata,'$.test_file_path') is null) missing
                    from read_parquet(?) group by test_case_name""", [raw_files])
            if db.execute("select count(*) from source_files where paths != 1 or missing != 0").fetchone()[0]:
                raise ValueError("ambiguous or missing upstream file")
            source = "(select l.*, f.file from read_parquet(?) l left join source_files f using(test))"
            if db.execute(f"select count(*) from {source} where file is null", parameters).fetchone()[0]:
                raise ValueError("a candidate has no upstream file")
            grouping = "day,pipeline_id,file"
        group_length = len(grouping.split(","))
        for design, (batch, cell) in designs.items():
            totals = {budget: Counter() for budget in BUDGETS}
            cursor = db.execute(f"""
              select {grouping},{batch} as b,{cell} as j,count(*) as n,
                     countif(eligible and not last_fail) as p,
                     countif(eligible and not last_fail and any_fail) as r
              from {source} group by all order by {grouping},b,j
            """, parameters)
            for _, rows in groupby(iter(cursor.fetchone, None), key=lambda row: row[:group_length]):
                sizes, pos, counts = Counter(), {}, Counter()
                for *_, i, j, n, p, r in rows:
                    sizes[i] += n
                    if p:
                        pos[i, j] = p
                        counts[j] += r
                for budget in BUDGETS:
                    k = {i: 1 if budget == "one" else (n * int(budget[:-3]) + 99) // 100
                         for i, n in sizes.items()}
                    result = solve(sizes, k, pos, counts)
                    total = totals[budget]
                    total.update(groups=1, candidates=sum(sizes.values()), recoveries=sum(counts.values()),
                                 positive=int(result.width > 0), endpoint=result.endpoint,
                                 component=result.component, local=result.local, width=result.width,
                                 strict_endpoint=int(result.endpoint > result.width),
                                 strict_component=int(result.component > result.width),
                                 strict_local=int(result.local > result.width),
                                 greedy_exact=int(result.greedy == result.width),
                                 direct_certificate=int(result.greedy == result.local))
                    if 0 < result.width < result.endpoint:
                        result = solve(sizes, k, pos, counts, certificate=True)
                        example = anonymous_certificate(sizes, k, pos, counts, result)
                        key = f"{window}/{design}/{budget}"
                        if key not in cases or rank_case(example) < rank_case(cases[key]):
                            cases[key] = example
            for budget, total in totals.items():
                panels.append(dict(window=window, design=design, budget=budget, **total))
            print(window, design, flush=True)
    db.close()
    output.mkdir(parents=True, exist_ok=True)
    prefix = "files-" if file_panels else ""
    with (output / (prefix + "production.csv")).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(panels[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(panels)
    (output / (prefix + "cuts.json")).write_text(json.dumps(cases, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="formal/data-study root from statistics replay")
    parser.add_argument("--output", type=Path, default=HERE)
    parser.add_argument("--files", action="store_true", help="repeat within native Playwright source files")
    args = parser.parse_args()
    analyze(args.data, args.output, args.files)
