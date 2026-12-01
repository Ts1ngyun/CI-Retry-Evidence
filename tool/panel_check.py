"""Exercise the engineer CLI against the pinned paired-ci replay. Emit aggregate results only."""
import argparse
import csv
import json
import tempfile
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from retry_audit import compare, generate, joined, manifest


def validate_terminal_profile(base, rich, ledger):
    """Require the declared XML terminal mapping to match each observed rich final attempt."""
    verified = 0
    for key, outcome in base.items():
        row = ledger[key]
        if row["matched"] != "True" or row["consistent"] != "True":
            raise ValueError("XML row lacks an independently matched, consistent ledger entry")
        if outcome.terminal is None:
            if row["xml_state"] != "skipped":
                raise ValueError("unsupported XML terminal shape in scored panel")
            continue
        final = rich[key]
        if row["expected"] != "passed" or final.expected_status != "passed":
            raise ValueError("terminal XML row lacks an expected-pass target")
        if final.terminal is None or outcome.terminal != final.terminal:
            raise ValueError("XML terminal marker does not match the observed final attempt")
        verified += 1
    return verified


def verify(directory, *, cost_cells=None):
    with (directory/"case-ledger.csv").open(newline="", encoding="utf-8") as src:
        ledger = [r for r in csv.DictReader(src) if r["day"] >= "2026-11-04"]
    selected = {"rate": defaultdict(set), "recent": defaultdict(set)}
    truth = 0
    for row in ledger:
        job = row["job"]
        key = row["project"], row["file"], row["title"]
        for policy, groups in selected.items():
            if row["sel_"+policy] == "1":
                groups[job].add(key)
        truth += (int(row["sel_rate"])-int(row["sel_recent"])) * (row["ever"] == "True")
    jobs = []
    for job in sorted({r["job"] for r in ledger}):
        entry = {"id": job}
        for field, suffix, fmt in (("base", "-junit.xml", "junit-terminal"), ("rich", "-results.json", "playwright")):
            path = directory/"cache"/(job+suffix)
            digest = Path(str(path)+".sha256").read_text().strip()
            entry[field] = dict(format=fmt, path=str(path.resolve()), sha256=digest)
        jobs.append(entry)

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"manifest.json"
        path.write_text(json.dumps(dict(target="unexpected", reports=jobs)))
        target, reports = manifest(path)
        # Independently check every resolved bit against the earlier native ledger.
        # Its binary ever label counts only failed and timedOut. The scored panel
        # uses expected passed for observed binary attempts and skips elsewhere.
        by_job = defaultdict(dict)
        for row in ledger:
            key = row["project"], row["file"], row["title"]
            if key in by_job[row["job"]]:
                raise ValueError("ambiguous case-ledger identity")
            by_job[row["job"]][key] = row
        verified_bits = {"terminal": 0, "ever": 0}
        verified_xml = 0
        for job, report in reports.items():
            base = report.base.read(target)[0]
            rich = report.rich.read(target)[0]
            if set(base) != set(rich) or set(base) != set(by_job[job]):
                raise ValueError("case-ledger and paired-report identities differ")
            verified_xml += validate_terminal_profile(base, rich, by_job[job])
            for key, outcome in joined(base, rich).items():
                row = by_job[job][key]
                for bit, column in (("terminal", "last"), ("ever", "ever")):
                    known = getattr(outcome, bit)
                    if known is not None:
                        if known != (row[column] == "True"):
                            raise ValueError(f"resolved {bit} differs from the independent ledger")
                        verified_bits[bit] += 1
        a, b = selected["rate"], selected["recent"]
        generic = {k: replace(r, base=replace(r.base, fmt="junit")) for k, r in reports.items()}
        inventory_only = compare(target, generic, a, b)
        opened = compare(target, reports, a, b, opened=set(reports))
        if any(r["base_only_on_join"] or r["rich_only_on_join"] or r["missing_selection_ids"]
               for r in opened["reports"]):
            raise ValueError("paired report population mismatch")
        if len(ledger) != sum(r["rows"] for r in opened["reports"]):
            raise ValueError("case-ledger population mismatch")
        stages = {}
        for kind in ("base", "presence", "count", "indices", "opened"):
            meta = None
            if kind in ("presence", "count", "indices"):
                meta = Path(tmp)/"meta.json"
                packed = json.dumps(generate(target, reports, kind), separators=(",", ":"), sort_keys=True)
                meta.write_bytes((packed+"\n").encode())
            result = opened if kind == "opened" else compare(target, reports, a, b, meta_path=meta)
            if cost_cells is not None:
                for detailed, initial in zip(opened["reports"], result["reports"]):
                    assert detailed["report"] == initial["report"]
                    cost_cells.append(dict(field=kind, job=initial["report"], base=initial["ever"],
                                           opened=detailed["ever"], rich_bytes=detailed["rich_bytes"]))
            lo, hi = result["ever"]
            if not lo <= truth <= hi:
                raise ValueError(f"{kind} misses ledger contrast")
            stages[kind] = {"ever": [lo, hi], "rich_bytes_read": result["rich_bytes"],
                            "metadata_bytes": meta.stat().st_size if meta else 0}
            if kind != "opened":
                chosen = set()
                while result["next_file"]:
                    chosen.add(result["next_file"]["report"])
                    result = compare(target, reports, a, b, opened=chosen, meta_path=meta)
                stages[kind]["greedy_certificate"] = dict(
                    verdict=result["verdict"], files=len(chosen), rich_bytes=result["rich_bytes"],
                    ever=result["ever"])
        ranged = [s["ever"] for s in stages.values()]
        for (lo, hi), (inner_lo, inner_hi) in zip(ranged, ranged[1:]):
            if not lo <= inner_lo <= inner_hi <= hi:
                raise ValueError("evidence stages do not nest")
        return dict(reports=len(reports), rows=len(ledger), budget=opened["budget"],
                    base_format="junit-terminal", verified_expected_pass_xml_terminals=verified_xml,
                    generic_junit_base_ever=inventory_only["ever"],
                    ledger_ever_contrast=truth, resolved_bits_checked=verified_bits,
                    base_bytes=opened["base_bytes"], stages=stages,
                    opened_unknown_ever=sum(r["unknown_ever_before_metadata"] for r in opened["reports"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paired_ci_dir", type=Path, help="replay directory with cache/ and case-ledger.csv")
    parser.add_argument("--expect", type=Path, help="verify against an aggregate JSON snapshot")
    args = parser.parse_args()
    results = verify(args.paired_ci_dir)
    if args.expect and results != json.loads(args.expect.read_text()):
        parser.exit(1, "panel aggregates differ from the supplied snapshot\n")
    print(json.dumps(results, indent=2))
