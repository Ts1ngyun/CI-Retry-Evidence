"""Time fresh CLI processes on deterministic generated inputs and check the resulting contrasts."""
import argparse
import csv
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from xml.etree import ElementTree as ET

from retry_audit import FIELDS

HERE = Path(__file__).resolve().parent


def inputs(folder, n):
    suite = ET.Element("testsuite", hostname="browser")
    specs = []
    oracle = 0
    with (folder/"a.csv").open("w", newline="") as a, (folder/"b.csv").open("w", newline="") as b:
        writers = [csv.writer(a), csv.writer(b)]
        for writer in writers:
            writer.writerow(FIELDS)
        for i in range(n):
            name = f"case-{i}"
            terminal = i % 37 == 0
            ever = terminal or i % 97 == 0
            case = ET.SubElement(suite, "testcase", classname="suite", name=name)
            if terminal:
                ET.SubElement(case, "failure")
            statuses = ["failed"] if terminal else ["failed", "passed"] if ever else ["passed"]
            attempts = [dict(status=s, retry=k) for k, s in enumerate(statuses)]
            tests = [dict(projectName="browser", expectedStatus="passed", results=attempts)]
            specs.append(dict(file="suite", title=name, tests=tests))
            side = i % 4
            if side < 2:
                writers[side].writerow(("job", "browser", "suite", name))
                oracle += (1 if side == 0 else -1) * ever
    (folder/"base.xml").write_bytes(ET.tostring(suite, encoding="utf-8"))
    (folder/"rich.json").write_text(json.dumps({"suites":[{"specs":specs}]}, separators=(",", ":")))
    (folder/"manifest.json").write_text(json.dumps({"reports":[{
        "id":"job","base":{"format":"junit-terminal","path":"base.xml"},"rich":{"format":"playwright","path":"rich.json"}}]}))
    return oracle


def benchmark(n, repeat):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        oracle = inputs(folder, n)
        field = folder/"field.json"
        manifest = str(folder/"manifest.json")
        cli = [sys.executable, str(HERE/"retry_audit.py")]
        compare = ["compare", manifest, "--a", str(folder/"a.csv"), "--b", str(folder/"b.csv"), "--json"]
        modes = {
            "base": compare,
            "generate_indices": ["metadata", manifest, "--kind", "indices"],
            "query_indices": compare + ["--metadata", str(field)],
            "open_rich": compare + ["--open-all"],
        }
        stages = {}
        for mode, args in modes.items():
            durations = []
            for _ in range(repeat):
                start = time.perf_counter()
                payload = subprocess.check_output(cli+args)
                durations.append(1000*(time.perf_counter()-start))
            stages[mode] = {"median_ms":round(statistics.median(durations), 2)}
            if mode == "generate_indices":
                field.write_bytes(payload)
            else:
                result = json.loads(payload)
                if not result["ever"][0] <= oracle <= result["ever"][1]:
                    raise ValueError(f"incorrect bound in {mode}")
                if mode != "base" and result["ever"] != [oracle, oracle]:
                    raise ValueError(f"{mode} failed to resolve exact synthetic truth")
                stages[mode]["ever"] = result["ever"]
        return {"rows":n,"python":platform.python_version(),"platform":platform.system(),
                "machine":platform.machine(),"processes_per_stage":repeat,
                "base_bytes":(folder/"base.xml").stat().st_size,"rich_bytes":(folder/"rich.json").stat().st_size,
                "index_bytes":field.stat().st_size,"oracle":oracle,"stages":stages}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=10000)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if args.rows <= 0 or args.rows % 4 or args.repeat <= 0:
        parser.error("rows must be a positive multiple of four and repeat must be positive")
    print(json.dumps(benchmark(args.rows, args.repeat), indent=2))
