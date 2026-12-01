"""Rebuild both comparison tables from a compact normalized panel, without network access."""

import argparse
from array import array
from collections import Counter
import csv
import hashlib
from itertools import combinations
import json
import lzma
import struct
import sys
from analyze import candidates, HERE, POLICIES

PROJECTS = ("Chromium", "WebKit")


def make_panel(cache, records, panel):
    with lzma.open(panel, "wb", preset=3) as out:
        out.write(b"RETRYEV1")
        for code, project in enumerate(PROJECTS):
            ids = {}
            for rec in (r for r in records if r["project"] == project and "files" in r):
                build = rec["build"]
                root = cache / project / str(build)
                primary, _ = candidates(root, rec, False)
                broad, _ = candidates(root, rec, True)
                assert primary.keys() <= broad.keys()
                for name in sorted(broad):
                    if name not in ids:
                        ids[name] = len(ids)
                # Rank ties deterministically before removing the path string.
                order = sorted(
                    broad,
                    key=lambda name: (
                        hashlib.sha256(f"{project}\0{build}\0{name}".encode()).digest(),
                        name,
                    ),
                )
                words = array("I")
                for name in order:
                    value = broad[name]
                    if name in primary:
                        assert value == primary[name]
                    status = 3 if value is None else value
                    words.append((ids[name] << 3) | ((name in primary) << 2) | status)
                if words.itemsize != 4:
                    raise ValueError("This build requires a 32-bit unsigned int type")
                if sys.byteorder != "little":
                    words.byteswap()
                out.write(struct.pack("<BII", code, build, len(words)))
                out.write(words.tobytes())


def read_panel(panel):
    with lzma.open(panel, "rb") as stream:
        if stream.read(8) != b"RETRYEV1":
            raise ValueError("Unknown panel format")
        while frame := stream.read(9):
            code, number, count = struct.unpack("<BII", frame)
            buf = stream.read(4 * count)
            if len(buf) != 4 * count:
                raise ValueError("Truncated frame")
            values = array("I")
            values.frombytes(buf)
            if sys.byteorder != "little":
                values.byteswap()
            yield PROJECTS[code], number, values


def verify(records, broad, panel):
    prefix = "broad-" if broad else ""
    inv = {
        (r["project"], int(r["build"])): r
        for r in csv.DictReader((HERE / (prefix + "inventory.csv")).open())
    }
    table = {
        (r["project"], int(r["build"]), int(r["budget_pct"]), r["left"], r["right"]): r
        for r in csv.DictReader((HERE / (prefix + "comparisons.csv")).open())
    }
    visited = set()
    source = {(r["project"], r["build"]): r for r in records}
    history = {p: [] for p in PROJECTS}
    for project, build, words in read_panel(panel):
        label = (project, build)
        assert label not in visited
        visited.add(label)
        # Python dict insertion order preserves the tie order supplied by the panel.
        data = {w >> 3: w & 3 for w in words if broad or w & 4}
        counts = Counter(data.values())
        fields = {
            "offered": len(data),
            "clean": counts[0],
            "terminal": counts[1],
            "recovered": counts[2],
            "unresolved": counts[3],
        }
        assert all(int(inv[label][k]) == v for k, v in fields.items()), label
        earlier = history[project]
        if len(earlier) >= 2:
            histories = {}
            for available, prev in earlier:
                if available > source[label]["started"]:
                    continue
                for idx, value in prev.items():
                    if value == 3:
                        continue
                    seen, fail, _ = histories.get(idx, (0, 0, False))
                    histories[idx] = (seen + 1, fail + (value == 1), value == 1)

            def recent(idx):
                return histories[idx][2] if idx in histories else 0.5

            def smooth(idx):
                n, f, _ = histories.get(idx, (0, 0, 0))
                return (1 + f) / (2 + n)

            orders = {
                "hash": list(data),
                "last": sorted(data, key=recent, reverse=True),
                "rate": sorted(data, key=smooth, reverse=True),
            }
            for pct in (10, 25, 50):
                budget = (len(data) * pct + 99) // 100
                sums = {}
                for policy in POLICIES:
                    sums[policy] = Counter(data[idx] for idx in orders[policy][:budget])
                for a, b in combinations(POLICIES, 2):
                    r = table.pop((project, build, pct, a, b))
                    term = sums[a][1] - sums[b][1]
                    ever = term + sums[a][2] - sums[b][2]
                    assert term == int(r["terminal"]) and ever == int(r["ever"])
                    left = set(orders[a][:budget])
                    right = set(orders[b][:budget])
                    lc = Counter(data[idx] for idx in left - right)
                    rc = Counter(data[idx] for idx in right - left)
                    assert len(left - right) == int(r["swap"])
                    p, n = lc[0] + lc[2], rc[0] + rc[2]
                    z = counts[0] + counts[2] - p - n
                    for field, target in {
                        "pos_pass": p,
                        "neg_pass": n,
                        "neutral_pass": z,
                        "pos_recovered": lc[2],
                        "neg_recovered": rc[2],
                        "recovered": counts[2],
                        "unresolved_pos": lc[3],
                        "unresolved_neg": rc[3],
                    }.items():
                        assert int(r[field]) == target
                    vals = []
                    for pools in (((-1, n), (0, z), (1, p)), ((1, p), (0, z), (-1, n))):
                        remaining = counts[2]
                        total = term
                        for value, cap in pools:
                            take = min(remaining, cap)
                            total += take * value
                            remaining -= take
                        assert remaining == 0
                        vals.append(total)
                    assert vals == [int(r["count_lo"]), int(r["count_hi"])]
                    assert (term - n, term + p) == (
                        int(r["no_count_lo"]),
                        int(r["no_count_hi"]),
                    )
        earlier.append((source[label]["available"], data))
    assert visited == set(inv) and not table


if __name__ == "__main__":
    from pathlib import Path

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "panel",
        type=Path,
        help="Path to a locally generated per-test binary projection.",
    )
    p.add_argument(
        "--build-from-cache",
        type=Path,
        help="Regenerate the compact projection from verified rich report files.",
    )
    args = p.parse_args()
    records = json.loads((HERE / "sources.json").read_text())
    if args.build_from_cache:
        make_panel(args.build_from_cache, records, args.panel)
    for broad in (False, True):
        verify(records, broad, args.panel)
    print(
        "Verified both inventories, every signed contrast and every count interval from the normalized panel"
    )
