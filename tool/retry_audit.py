#!/usr/bin/env python3
"""Bound the difference in test failures captured by two equal-size selections."""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Optional
from xml.etree.ElementTree import ParseError

from report_readers import FORMATS, UNKNOWN, Outcome, load_json, read_rows, string

FIELDS = ("report", "context", "class", "name")
SCHEMA = "retry-audit/2"
KINDS = ("presence", "count", "indices")


def integer(value, description, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{description} must be an integer >= {minimum}")
    return value


def file_ref(folder, obj):
    if not isinstance(obj, dict) or not isinstance(obj.get("format"), str) or obj["format"] not in FORMATS:
        raise ValueError(f"report format must be one of {sorted(FORMATS)}")
    digest = obj.get("sha256")
    if digest is not None and (not isinstance(digest, str) or len(digest) != 64
                               or any(c not in "0123456789abcdef" for c in digest)):
        raise ValueError("expected a lowercase SHA-256 digest")
    return FileRef(folder / string(obj.get("path"), "report path"), obj["format"], digest)


@dataclass(frozen=True)
class FileRef:
    path: Path
    fmt: str
    digest: Optional[str]

    def read(self, target):
        raw = self.path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if self.digest is not None and self.digest != digest:
            raise ValueError(f"SHA-256 mismatch for {self.path}")
        try:
            return read_rows(raw, self.fmt, target), digest, len(raw)
        except (ValueError, ParseError) as exc:
            raise ValueError(f"{self.path}: {exc}") from exc


@dataclass(frozen=True)
class Report:
    base: FileRef
    rich: Optional[FileRef]
    cost: Optional[int]


def manifest(path):
    data = load_json(path.read_bytes())
    if not isinstance(data, dict) or not isinstance(data.get("reports"), list) or not data["reports"]:
        raise ValueError("manifest must contain a nonempty reports array")
    target = data.get("target", "unexpected")
    if target not in ("native", "unexpected"):
        raise ValueError("target must be native or unexpected")
    reports = {}
    for entry in data["reports"]:
        if not isinstance(entry, dict):
            raise ValueError("expected a report object")
        rid = string(entry.get("id"), "report id")
        if rid in reports:
            raise ValueError(f"duplicate report id {rid!r}")
        base = file_ref(path.parent, entry.get("base"))
        rich = file_ref(path.parent, entry["rich"]) if "rich" in entry else None
        if target == "native" and any(ref and ref.fmt == "junit-terminal" for ref in (base, rich)):
            raise ValueError("junit-terminal requires the unexpected target; use Playwright JSON for native outcomes")
        cost = entry.get("cost_bytes")
        if cost is not None:
            integer(cost, "cost_bytes", 1)
        reports[rid] = Report(base, rich, cost)
    return target, reports


def selection(path):
    keys = defaultdict(set)
    with path.open(encoding="utf-8-sig", newline="") as src:
        table = csv.DictReader(src)
        if tuple(table.fieldnames or ()) != FIELDS:
            raise ValueError(f"{path}: expected CSV header {','.join(FIELDS)}")
        for index, row in enumerate(table, 2):
            if None in row or None in row.values() or not row["report"] or not row["name"]:
                raise ValueError(f"{path}:{index}: incomplete or extra fields")
            key = (row["context"], row["class"], row["name"])
            if key in keys[row["report"]]:
                raise ValueError(f"{path}:{index}: duplicate selected identity")
            keys[row["report"]].add(key)
    return keys


def merge(a, b):
    def bit(x, y):
        if x is not None and y is not None and x != y:
            raise ValueError("base and rich outcomes disagree")
        return y if x is None else x

    if a.expected_status is not None and b.expected_status is not None and a.expected_status != b.expected_status:
        raise ValueError("base and rich expected statuses disagree")
    terminal, ever = bit(a.terminal, b.terminal), bit(a.ever, b.ever)
    if terminal is True:
        ever = bit(ever, True)
    if ever is False:
        terminal = bit(terminal, False)
    return Outcome(terminal, ever, a.expected_status or b.expected_status)


def joined(rows, detailed):
    combined = {}
    for key, base in rows.items():
        try:
            combined[key] = merge(base, detailed.get(key, UNKNOWN))
        except ValueError as exc:
            raise ValueError(f"{exc} at {key!r}; check identity and target") from exc
    return combined


def free_case(outcome):
    return outcome.terminal is False and outcome.ever is None


def field_data(rows, combined, kind):
    """Field counts only additional recoveries among originally free terminal passes."""
    unresolved = []
    recovered = []
    for pos, (key, base) in enumerate(rows.items()):
        if free_case(base):
            ever = combined[key].ever
            if ever is None:
                unresolved.append(pos)
            elif ever:
                recovered.append(pos)
    values = {"presence": bool(recovered), "count": len(recovered), "indices": recovered}
    return {"unresolved": unresolved, "value": values[kind]}


def generate(target, reports, kind):
    result = {}
    for rid, report in reports.items():
        if report.rich is None:
            continue
        rows, digest, _ = report.base.read(target)
        detailed, rich_digest, _ = report.rich.read(target)
        data = field_data(rows, joined(rows, detailed), kind)
        result[rid] = dict(base=[report.base.fmt, digest], rich=[report.rich.fmt, rich_digest],
                           rows=len(rows), **data)
    return dict(schema=SCHEMA, target=target, kind=kind, reports=result)


def positions(value, allowed, desc):
    if not isinstance(value, list) or any(type(i) is not int or i not in allowed for i in value):
        raise ValueError(f"invalid {desc} positions")
    result = set(value)
    if len(value) != len(result):
        raise ValueError(f"duplicate {desc} positions")
    return result


def load_metadata(path, target, reports):
    if path is None:
        return None, {}
    data = load_json(path.read_bytes())
    if (not isinstance(data, dict) or data.get("schema") != SCHEMA or data.get("target") != target
            or data.get("kind") not in KINDS or not isinstance(data.get("reports"), dict)):
        raise ValueError("metadata schema or target mismatch")
    if set(data["reports"]) - reports.keys():
        raise ValueError("metadata contains a report id outside this manifest")
    return data["kind"], data["reports"]


def decode_field(record, kind, rows, digest, report, rich_digest):
    free = {i for i, v in enumerate(rows.values()) if free_case(v)}
    if not isinstance(record, dict) or record.get("base") != [report.base.fmt, digest]:
        raise ValueError("metadata base format or SHA-256 mismatch")
    if integer(record.get("rows"), "metadata population") != len(rows):
        raise ValueError("metadata row count mismatch")
    binding = record.get("rich")
    if (report.rich is None or not isinstance(binding, list) or len(binding) != 2
            or binding[0] != report.rich.fmt or not isinstance(binding[1], str)
            or len(binding[1]) != 64 or any(c not in "0123456789abcdef" for c in binding[1])):
        raise ValueError("invalid metadata rich report binding")
    expected = rich_digest or report.rich.digest
    if expected is not None and binding[1] != expected:
        raise ValueError("metadata rich SHA-256 mismatch")
    covered = free - positions(record.get("unresolved"), free, "unresolved")
    value = record.get("value")
    if kind == "indices":
        known = positions(value, covered, "recovered")
        return covered, known, None
    if kind == "presence":
        if type(value) is not bool or (value and not covered):
            raise ValueError("invalid recovery presence")
        counts = (1, len(covered)) if value else (0, 0)
    else:
        if integer(value, "recovery count") > len(covered):
            raise ValueError("infeasible recovery count")
        counts = (value, value)
    return covered, None, counts


def extrema(weights, low_count, high_count):
    """Choose between low_count and high_count weights from the cell."""
    positive, negative, neutral = weights[1], weights[-1], weights[0]
    return (-min(negative, high_count) + max(0, low_count - negative - neutral),
            min(positive, high_count) - max(0, low_count - positive - neutral))


def interval_add(bounds, weight, observed):
    if observed is None:
        bounds[0] += min(0, weight)
        bounds[1] += max(0, weight)
    elif observed:
        bounds[0] += weight
        bounds[1] += weight


def verdict(bounds, margin=1):
    lo, hi = bounds
    if lo >= margin:
        return "A"
    if hi <= -margin:
        return "B"
    if lo == hi == 0:
        return "tie"
    if -margin < lo and hi < margin:
        return "within_margin"
    return "undetermined"


def compare_report(rid, report, target, a, b, opened, kind, fields):
    rows, digest, base_bytes = report.base.read(target)
    combined = rows
    rich_bytes, rich_digest = 0, None
    misses = extras = 0
    if opened:
        if report.rich is None:
            raise ValueError(f"{rid}: no rich file configured")
        detailed, rich_digest, rich_bytes = report.rich.read(target)
        combined = joined(rows, detailed)
        misses = len(rows.keys() - detailed.keys())
        extras = len(detailed.keys() - rows.keys())
    covered, known, counts = set(), None, None
    if rid in fields:
        covered, known, counts = decode_field(fields[rid], kind, rows, digest, report, rich_digest)
        if opened:
            observed = field_data(rows, combined, kind)
            if any(fields[rid][k] != v for k, v in observed.items()):
                raise ValueError(f"{rid}: metadata disagrees with the rich report")
            covered = set()  # The opened report supplies all available row-level bits.
    ever, terminal, weights = [0, 0], [0, 0], Counter()
    missing = (a | b) - rows.keys()
    unknown_terminal = unknown_ever = 0
    for pos, (key, result) in enumerate(combined.items()):
        w = int(key in a) - int(key in b)
        interval_add(terminal, w, result.terminal)
        unknown_terminal += result.terminal is None
        unknown_ever += result.ever is None
        if pos in covered:
            if known is None:
                weights[w] += 1
            else:
                interval_add(ever, w, pos in known)
        else:
            interval_add(ever, w, result.ever)
    if counts is not None and covered:
        low, high = extrema(weights, *counts)
        ever[0] += low
        ever[1] += high
    resolvable_width = ever[1] - ever[0]
    for key in missing:
        w = int(key in a) - int(key in b)
        interval_add(terminal, w, None)
        interval_add(ever, w, None)
    return dict(report=rid, rows=len(rows), selected_a=len(a), selected_b=len(b), shared=len(a & b),
                terminal=terminal, ever=ever, base_bytes=base_bytes, rich_bytes=rich_bytes,
                missing_selection_ids=len(missing), unknown_terminal_rows=unknown_terminal,
                unknown_ever_before_metadata=unknown_ever, metadata_covered_rows=len(covered),
                rich_opened=opened, base_only_on_join=misses, rich_only_on_join=extras,
                candidate_width=resolvable_width)


def compare(target, reports, a, b, opened=(), meta_path=None, margin=1):
    integer(margin, "margin", 1)
    if set(opened) - reports.keys():
        raise ValueError("unknown report id in --open")
    if (a.keys() | b.keys()) - reports.keys():
        raise ValueError("selected report id is absent from the manifest")
    if sum(map(len, a.values())) != sum(map(len, b.values())):
        raise ValueError("A and B must select equal numbers of test instances")
    kind, fields = load_metadata(meta_path, target, reports)
    details = [compare_report(k, r, target, a.get(k, set()), b.get(k, set()), k in opened, kind, fields)
               for k, r in reports.items()]
    terminal = [sum(d["terminal"][i] for d in details) for i in (0, 1)]
    ever = [sum(d["ever"][i] for d in details) for i in (0, 1)]
    result = dict(schema=SCHEMA, target=target, budget=sum(d["selected_a"] for d in details),
                  terminal=terminal, ever=ever, verdict=verdict(ever), margin=margin,
                  margin_verdict=verdict(ever, margin), next_file=None, unpriced_reports=[],
                  base_bytes=sum(d["base_bytes"] for d in details),
                  rich_bytes=sum(d["rich_bytes"] for d in details), reports=details)
    if result["margin_verdict"] != "undetermined":
        return result
    options = []
    for d in details:
        rid = d["report"]
        report = reports[rid]
        width = d["candidate_width"]
        if not report.rich or d["rich_opened"] or not width:
            continue
        cost = report.cost
        if cost is None:
            try:
                cost = report.rich.path.stat().st_size
            except OSError:
                pass
        if not cost:
            result["unpriced_reports"].append(rid)
            continue
        options.append((-Fraction(width, cost), rid, cost, width))
    if options:
        _, rid, cost, width = min(options)
        result["next_file"] = dict(report=rid, path=str(reports[rid].rich.path),
                                   cost_bytes=cost, potential_width_reduction=width)
    return result


def readable(result):
    lo, hi = result["ever"]
    print(f"A minus B, {result['budget']} tests per list, target {result['target']}")
    print(f"Terminal {result['terminal']}   Ever failed [{lo}, {hi}]   Winner {result['verdict']}")
    print(f"Decision at margin {result['margin']}    {result['margin_verdict']}")
    print(f"Input report bytes    base {result['base_bytes']}    rich {result['rich_bytes']}")
    total_missing = sum(r["missing_selection_ids"] for r in result["reports"])
    unknown = sum(r["unknown_ever_before_metadata"] for r in result["reports"])
    print(f"Unmatched selected identities    {total_missing}    Unresolved base/join rows before metadata    {unknown}")
    suggestion = result["next_file"]
    if suggestion:
        print(f"Next file    {suggestion['path']}    report {suggestion['report']}    "
              f"up to {suggestion['potential_width_reduction']} width units for {suggestion['cost_bytes']} bytes")
    else:
        print("Next file    none")
    if result["unpriced_reports"]:
        print("No byte cost available for    " + ", ".join(result["unpriced_reports"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    inventory = commands.add_parser("inventory", help="write base-report test identities as CSV")
    generate_cmd = commands.add_parser("metadata", help="read rich reports and write compact metadata as JSON")
    audit = commands.add_parser("compare", help="bound A-minus-B failure captures")
    for cmd in (inventory, generate_cmd, audit):
        cmd.add_argument("manifest", type=Path)
    generate_cmd.add_argument("--kind", choices=KINDS, required=True)
    audit.add_argument("--a", type=Path, required=True)
    audit.add_argument("--b", type=Path, required=True)
    audit.add_argument("--metadata", type=Path)
    audit.add_argument("--open", action="append", default=[], metavar="REPORT_ID")
    audit.add_argument("--open-all", action="store_true")
    audit.add_argument("--margin", type=int, default=1, help="minimum capture difference for a material win")
    audit.add_argument("--json", action="store_true", help="write per-report bounds and accounting")
    args = parser.parse_args(argv)
    try:
        target, reports = manifest(args.manifest)
        if args.action == "inventory":
            rows = []
            for rid, report in reports.items():
                base, _, _ = report.base.read(target)
                rows.extend((rid, *key) for key in base)
            writer = csv.writer(sys.stdout)
            writer.writerow(FIELDS)
            writer.writerows(rows)
        elif args.action == "metadata":
            print(json.dumps(generate(target, reports, args.kind), separators=(",", ":"), sort_keys=True))
        else:
            opened = set(args.open)
            if args.open_all:
                opened.update(k for k, r in reports.items() if r.rich)
            result = compare(target, reports, selection(args.a), selection(args.b), opened, args.metadata, args.margin)
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                readable(result)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(2, f"retry-audit: {exc}\n")


if __name__ == "__main__":
    main()
