"""Round-trip fixed and producer-verified marker packets on the paired nightly replay."""
import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import comb
from pathlib import Path
import struct
import sys
from xml.etree import ElementTree as ET
import zlib

from study import answers

HERE = Path(__file__).resolve().parent
HEADER = struct.Struct(">BI32s32sB")
IDENTITY, JOINT, VERIFIED_MARKERS = 0, 1, 3  # Mode 2 is the existing coordinate packet.


def inventory(xml, table):
    doc = json.loads(table)
    if doc["format"] != 1 or doc["base_sha256"] != sha256(xml).hexdigest():
        raise ValueError("selection table does not match XML")
    indices, weights, predicted = [], [], []
    cases = ET.fromstring(xml).findall("./testsuite/testcase")
    for index, (case, mask) in enumerate(zip(cases, doc["selection_masks"], strict=True)):
        if type(mask) is not int or not 0 <= mask < 512:
            raise ValueError("invalid nine-policy selection mask")
        if case.find("failure") is not None or case.find("error") is not None:
            continue
        if case.find("skipped") is None and any(
                "[[ATTACHMENT|" in (out.text or "") for out in case.findall("system-out")):
            predicted.append(len(weights))
        indices.append(index)
        weights.append(tuple(((mask >> (3*b+p)) & 1) - ((mask >> (3*b+2)) & 1)
                             for b in range(3) for p in range(2)))
    return indices, weights, tuple(predicted)


def score(weights, recovered):
    return tuple(sum(weights[i][j] for i in recovered) for j in range(6))


def width_bytes(states):
    return ((states-1).bit_length()+7)//8


def identity_unrank(n, r, rank):
    result = []
    for order in range(r, 0, -1):
        lo, hi = order-1, n
        while hi-lo > 1:
            mid = (lo+hi)//2
            if comb(mid, order) <= rank:
                lo = mid
            else:
                hi = mid
        result.append(lo)
        rank -= comb(lo, order)
        n = lo
    return tuple(reversed(result))


def encode(xml, table, recovered, family, *, use_marker):
    _, weights, predicted = inventory(xml, table)
    n, r = len(weights), len(recovered)
    if tuple(sorted(set(recovered))) != recovered or any(i < 0 or i >= n for i in recovered):
        raise ValueError("expected sorted distinct free-row indices")
    if family not in (IDENTITY, JOINT):
        raise ValueError("unsupported workload")
    mode = family
    payload = b""
    if use_marker and predicted == recovered:
        mode = VERIFIED_MARKERS
    elif mode == IDENTITY:
        rank = sum(comb(i, order) for order, i in enumerate(recovered, 1))
        payload = rank.to_bytes(width_bytes(comb(n, r)), "big")
    else:
        space = answers(Counter(weights), r, 6)
        rank = space.index(score(weights, recovered))
        payload = rank.to_bytes(width_bytes(len(space)), "big")
    return HEADER.pack(1, r, sha256(xml).digest(), sha256(table).digest(), mode) + payload


def decode(xml, table, packet, family):
    if len(packet) < HEADER.size:
        raise ValueError("truncated header")
    version, r, base_hash, table_hash, mode = HEADER.unpack_from(packet)
    if version != 1 or base_hash != sha256(xml).digest() or table_hash != sha256(table).digest():
        raise ValueError("packet version or input digest mismatch")
    if family not in (IDENTITY, JOINT) or mode not in (family, VERIFIED_MARKERS):
        raise ValueError("wrong packet mode")
    _, weights, predicted = inventory(xml, table)
    n = len(weights)
    if r > n:
        raise ValueError("recovery count exceeds inventory")
    payload = packet[HEADER.size:]
    if mode == VERIFIED_MARKERS:
        if payload or len(predicted) != r:
            raise ValueError("invalid marker packet")
        return predicted if family == IDENTITY else score(weights, predicted)
    space = answers(Counter(weights), r, 6) if family == JOINT else None
    states = len(space) if family == JOINT else comb(n, r)
    rank = int.from_bytes(payload, "big")
    if len(payload) != width_bytes(states) or rank >= states:
        raise ValueError("invalid rank payload")
    return space[rank] if family == JOINT else identity_unrank(n, r, rank)


def controls():
    # Both false-positive and false-negative predictions occur at the same count.
    from itertools import combinations
    cases = list(range(4))
    worlds = [rows for r in range(5) for rows in combinations(cases, r)]
    tested = fallback = 0
    for predictions in worlds:
        body = "".join("<testcase>" + ("<system-out>[[ATTACHMENT|a]]</system-out>"
                       if i in predictions else "") + "</testcase>" for i in cases)
        xml = ("<testsuites><testsuite>"+body+"</testsuite></testsuites>").encode()
        doc = {"format": 1, "base_sha256": sha256(xml).hexdigest(), "selection_masks": [1, 2, 4, 0]}
        table = json.dumps(doc).encode()
        for recovered in worlds:
            for mode in (IDENTITY, JOINT):
                packet = encode(xml, table, recovered, mode, use_marker=True)
                used_marker = HEADER.unpack_from(packet)[-1] == VERIFIED_MARKERS
                if used_marker != (predictions == recovered):
                    raise AssertionError("producer accepted incorrect marker identities")
                expected = recovered if mode == IDENTITY else score(inventory(xml, table)[1], recovered)
                if decode(xml, table, packet, mode) != expected:
                    raise AssertionError("synthetic round-trip mismatch")
                fallback += int(not used_marker)
                tested += 1
    for bad_xml, bad_table, bad_packet in ((xml+b" ",table,packet), (xml,table+b" ",packet),
                                           (xml,table,packet+b"x"), (xml,table,packet[:10])):
        try:
            decode(bad_xml, bad_table, bad_packet, JOINT)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid input or malformed packet accepted")
    return dict(roundtrips=tested, fallback_roundtrips=fallback, rejected_input_or_framing_changes=4)


def replay(root):
    pair = root / "formal/paired-ci"
    sys.path.insert(0, str(pair))
    from analyze import load_checked
    spec = spec_from_file_location("cost_ledger", root / "submission/audit-cost/cost-ledger.py")
    ledger = module_from_spec(spec)
    spec.loader.exec_module(ledger)
    counts = json.loads((HERE.parent / "submission/audit-cost/counts.json").read_text())
    hashes = {(r["job"], r["kind"]): r["sha256"] for r in
              json.loads((HERE.parent / "sources/nightly.json").read_text())}
    jobs = sorted(counts)
    pairs = [(load_checked(job+"-junit.xml"), load_checked(job+"-results.json")) for job in jobs]
    tables = ledger.policy_tables(jobs, pairs)
    totals = {name: Counter() for name in ("identity", "joint", "verified_identity", "verified_joint")}
    report = Counter(jobs=len(jobs))
    for job, (xml, rich), table in zip(jobs, pairs, tables, strict=True):
        for name, blob in (("junit.xml", xml), ("results.json", rich)):
            if sha256(blob).hexdigest() != hashes[job, name]:
                raise ValueError("source hash mismatch")
        chains = ledger.aligned(xml, rich)
        indices, weights, predicted = inventory(xml, table)
        failed = {"failed","timedOut"}
        recovered = tuple(i for i, row in enumerate(indices) if any(s in failed for s in chains[row]))
        if len(recovered) != counts[job]:
            raise ValueError("recovery count differs from frozen cohort")
        report.update(free_rows=len(weights), recoveries=len(recovered),
                      jobs_with_recoveries=int(bool(recovered)),
                      marker_matches=int(recovered == predicted),
                      false_positives=len(set(predicted)-set(recovered)),
                      false_negatives=len(set(recovered)-set(predicted)))
        for name, total in totals.items():
            family = IDENTITY if name.endswith("identity") else JOINT
            packet = encode(xml, table, recovered, family, use_marker=name.startswith("verified_"))
            expected = recovered if family == IDENTITY else score(weights, recovered)
            if decode(xml, table, packet, family) != expected:
                raise AssertionError("native round-trip mismatch")
            total.update(raw_bytes=len(packet), payload_bytes=len(packet)-HEADER.size,
                         zlib6_bytes=len(zlib.compress(packet, 6)),
                         marker_mode_jobs=int(HEADER.unpack_from(packet)[-1] == VERIFIED_MARKERS))
    return {"header_bytes_per_job": HEADER.size, "cohort": report, "packets": totals, "controls": controls()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay_root", type=Path, nargs="?", help="omit to run synthetic controls only")
    args = parser.parse_args()
    result = replay(args.replay_root.resolve()) if args.replay_root else controls()
    print(json.dumps(result, indent=2))
