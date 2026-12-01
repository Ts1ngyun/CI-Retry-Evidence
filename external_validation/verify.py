"""Verify the distributed aggregate certificates without acquiring upstream data."""

from collections import Counter
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def records(path):
    with path.open() as fh:
        for row in csv.DictReader(fh):
            yield {
                k: (v if k in ("project", "left", "right") else int(v) if v else None)
                for k, v in row.items()
            }


def check(prefix):
    inv = {
        (r["project"], r["build"]): r
        for r in records(ROOT / (prefix + "inventory.csv"))
    }
    src = json.loads((ROOT / "sources.json").read_text())
    assert len(inv) == 40 and set(inv) == {(r["project"], r["build"]) for r in src}
    summary = {}
    for project in ("Chromium", "WebKit"):
        builds = [r for r in src if r["project"] == project]
        for idx, r in enumerate(builds):
            stat = inv[project, r["build"]]
            assert stat["offered"] == sum(
                stat[k] for k in ("terminal", "clean", "recovered", "unresolved")
            )
            assert stat["history_at_gate"] == sum(
                p["available"] <= r["started"] for p in builds[:idx]
            )
        totals = Counter()
        for r in builds[2:]:
            for k in ("offered", "terminal", "recovered", "unresolved"):
                totals[k] += inv[project, r["build"]][k]
        summary[project] = dict(
            scored_instances=totals["offered"],
            terminal=totals["terminal"],
            recovered=totals["recovered"],
            unresolved=totals["unresolved"],
            comparisons=0,
            strict=0,
            threshold_results=0,
            primary_no_count_unique=0,
            primary_count_unique=0,
        )
    seen = set()
    for r in records(ROOT / (prefix + "comparisons.csv")):
        key = tuple(r[k] for k in ("project", "build", "budget_pct", "left", "right"))
        assert key not in seen
        seen.add(key)
        st = inv[key[:2]]
        s = summary[r["project"]]
        assert (
            r["offered"] == st["offered"]
            and r["budget"] == (r["offered"] * r["budget_pct"] + 99) // 100
        )
        assert (
            r["history_builds"] == st["history_at_gate"]
            and r["margin"] == (r["offered"] + 999) // 1000
        )
        assert r["terminal"] + r["pos_recovered"] - r["neg_recovered"] == r["ever"]
        p, n, z = (r[k] for k in ("pos_pass", "neg_pass", "neutral_pass"))
        h = r["recovered"]
        t = r["terminal"]
        m = r["margin"]
        assert p + n + z == st["clean"] + st["recovered"] and h == st["recovered"]
        assert (r["no_count_lo"], r["no_count_hi"]) == (t - n, t + p)
        low = t + max(0, h - n - z) - min(h, n)
        high = t + min(h, p) - max(0, h - p - z)
        assert (low, high) == (r["count_lo"], r["count_hi"]) and low <= r[
            "ever"
        ] <= high
        assert r["reversal"] == int(t * r["ever"] < 0)
        assert r["material"] == int(
            t * r["ever"] < 0 and min(abs(t), abs(r["ever"])) >= m
        )
        assert r["possible_with_count"] == int(
            t <= -m and high >= m or t >= m and low <= -m
        )
        s["comparisons"] += 1
        s["strict"] += r["reversal"]
        s["threshold_results"] += r["material"]
        if (r["budget_pct"], r["left"], r["right"]) == (25, "rate", "last"):
            assert r["unresolved_pos"] == r["unresolved_neg"] == 0
            s["primary_no_count_unique"] += int((t - n) * (t + p) > 0)
            s["primary_count_unique"] += int(low * high > 0)
    assert len(seen) == 324
    return summary


if __name__ == "__main__":
    actual = {"primary": check(""), "all_expectations": check("broad-")}
    if actual != json.loads((ROOT / "summary.json").read_text()):
        raise SystemExit("Aggregate summary mismatch")
    print(
        "Verified 40 inventories and 324 comparison certificates for each of the two outcome targets"
    )
