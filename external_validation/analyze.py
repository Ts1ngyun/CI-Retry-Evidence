"""Compare equal-size selections in the registered external production reports."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from itertools import combinations
import json
from pathlib import Path
import sys

from fetch import HERE

FAIL = {
    "FAIL",
    "CRASH",
    "TIMEOUT",
    "TEXT",
    "IMAGE",
    "IMAGE+TEXT",
    "AUDIO",
    "MISSING",
    "LEAK",
}
POLICIES = ("rate", "last", "hash")


def leaves(node, key, path=""):
    if key in node and not isinstance(node[key], dict):
        yield sys.intern(path), node
    else:
        for name, child in node.items():
            yield from leaves(child, key, (path + "/" if path else "") + name)


def checked(root, entry):
    data = (root / entry["name"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("Checksum mismatch " + str(root / entry["name"]))
    if data.startswith(b"ADD_RESULTS("):
        assert data.rstrip().endswith((b");", b")"))
        data = data.strip()[len(b"ADD_RESULTS(") :].rstrip(b";")[:-1]
    return json.loads(data)


def outcome(tokens):
    if not tokens or set(tokens) - FAIL - {"PASS"}:
        return None
    # 0 = clean pass, 1 = terminal non-pass, 2 = terminal pass with earlier non-pass.
    return 1 if tokens[-1] != "PASS" else 2 if any(x != "PASS" for x in tokens) else 0


def candidates(root, record, broad):
    src = record["project"]
    data = checked(root, record["files"][0])
    explicit = dict(leaves(data["tests"], "actual"))
    selected = {}
    extra = Counter()
    if src == "WebKit":
        stats = checked(root, record["files"][1])
        identity = set(k for k, _ in leaves(stats, "results"))
        others = set(data["other_crashes"])
        assert explicit.keys() <= identity
        suppressed = identity - explicit.keys() - others
        # Check that every inferred PASS is accounted for in an independent header
        # computed by the producer's first-status counter.
        first_pass = sum(v["actual"].split()[0] == "PASS" for v in explicit.values())
        assert len(suppressed) + first_pass == data["num_passes"]
        selected = dict.fromkeys(suppressed, 0)
        extra.update(
            stats_paths=len(identity),
            suppressed_passes=len(suppressed),
            other_crashes=len(others),
        )
    for k, v in explicit.items():
        if (not broad and v["expected"] != "PASS") or (
            broad and not (set(v["expected"].split()) - {"SKIP"})
        ):
            continue
        tokens = v["actual"].split()
        if src == "WebKit":
            # The source encodes repeated-initial outcomes as an unordered set.
            # Each verified command uses the single-run defaults and at most one retry.
            assert len(tokens) <= 2 and len(set(tokens)) == len(tokens), (
                record["build"],
                tokens,
            )
            if tokens[-1] == "PASS" and len(tokens) > 1:
                allowed_reports = {"FLAKY", "REGRESSION"} if broad else {"FLAKY"}
                assert v.get("report") in allowed_reports
        selected[k] = outcome(tokens)
    tally = Counter(selected.values())
    return selected, dict(
        project=src,
        build=record["build"],
        explicit=len(explicit),
        **extra,
        offered=len(selected),
        clean=tally[0],
        terminal=tally[1],
        recovered=tally[2],
        unresolved=tally[None],
        interrupted=int(data["interrupted"]),
    )


def interval(delta, pos, neg, neutral, count):
    low = max(0, count - neg - neutral) - min(count, neg)
    high = min(count, pos) - max(0, count - pos - neutral)
    return delta + low, delta + high


def score(project, build, rows, earlier, inventory):
    n = len(rows)
    history = defaultdict(lambda: [0, 0, 0])
    for previous in earlier:
        for name, value in previous.items():
            if value is None:
                continue
            accum = history[name]
            accum[0] += 1
            accum[1] += value == 1
            accum[2] = value == 1
    tie = {
        k: hashlib.sha256(f"{project}\0{build}\0{k}".encode()).digest() for k in rows
    }
    ranks = {"hash": sorted(rows, key=lambda k: (tie[k], k))}
    for policy in POLICIES[:2]:

        def key(k):
            rec = history.get(k)
            s = (
                0.5
                if rec is None
                else (1 + rec[1]) / (2 + rec[0])
                if policy == "rate"
                else rec[2]
            )
            return -s, tie[k], k

        ranks[policy] = sorted(rows, key=key)
    known = n - inventory["unresolved"]
    for pct in (10, 25, 50):
        budget = (n * pct + 99) // 100
        chosen = {p: set(ranks[p][:budget]) for p in POLICIES}
        for a, b in combinations(POLICIES, 2):
            left, right = chosen[a] - chosen[b], chosen[b] - chosen[a]
            assert len(left) == len(right)
            lc, rc = (Counter(rows[k] for k in keys) for keys in (left, right))
            term = lc[1] - rc[1]
            ever = term + lc[2] - rc[2]
            pos = lc[0] + lc[2]
            neg = rc[0] + rc[2]
            neutral = known - inventory["terminal"] - pos - neg
            recoveries = inventory["recovered"]
            lo, hi = interval(term, pos, neg, neutral, recoveries)
            assert term - neg <= lo <= ever <= hi <= term + pos
            margin = (n + 999) // 1000
            yield dict(
                project=project,
                build=build,
                budget_pct=pct,
                left=a,
                right=b,
                history_builds=len(earlier),
                offered=n,
                budget=budget,
                swap=len(left),
                terminal=term,
                ever=ever,
                pos_pass=pos,
                neg_pass=neg,
                neutral_pass=neutral,
                recovered=recoveries,
                pos_recovered=lc[2],
                neg_recovered=rc[2],
                unresolved_pos=lc[None],
                unresolved_neg=rc[None],
                no_count_lo=term - neg,
                no_count_hi=term + pos,
                count_lo=lo,
                count_hi=hi,
                margin=margin,
                reversal=int(term * ever < 0),
                material=int(term * ever < 0 and min(abs(term), abs(ever)) >= margin),
                possible_with_count=int(
                    (term <= -margin and hi >= margin)
                    or (term >= margin and lo <= -margin)
                ),
            )


def csvout(path, rows, verify):
    import io

    stream = io.StringIO(newline="")
    fields = list(dict.fromkeys(k for r in rows for k in r))
    w = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    finish(path, stream.getvalue(), verify)


def finish(path, data, verify):
    if verify:
        if path.read_text() != data:
            raise SystemExit("Reproduction mismatch " + str(path))
    else:
        path.write_text(data)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--verify", action="store_true")
    p.add_argument(
        "--all-expectations",
        action="store_true",
        help="Post hoc native non-PASS sensitivity",
    )
    a = p.parse_args()
    manifest = json.loads((HERE / "sources.json").read_text())
    inv = []
    results = []
    for src in ("Chromium", "WebKit"):
        previous = []
        for r in (row for row in manifest if row["project"] == src and "files" in row):
            build = r["build"]
            assert r["started"] <= r["available"]
            rows, inventory = candidates(
                a.cache / src / str(build), r, a.all_expectations
            )
            history = [v for prev, v in previous if prev["available"] <= r["started"]]
            inventory["history_at_gate"] = len(history)
            inv.append(inventory)
            if len(previous) >= 2:
                results.extend(score(src, build, rows, history, inventory))
            previous.append((r, rows))
    prefix = "broad-" if a.all_expectations else ""
    csvout(HERE / (prefix + "inventory.csv"), inv, a.verify)
    csvout(HERE / (prefix + "comparisons.csv"), results, a.verify)
    print(
        "Verified" if a.verify else "Wrote",
        len(inv),
        "inventories and",
        len(results),
        "comparisons",
    )


if __name__ == "__main__":
    main()
