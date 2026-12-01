"""Offline regressions and independent enumeration of small count cells."""
import csv
import itertools
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from report_readers import Outcome, UNKNOWN, playwright_outcome, read_rows
from panel_check import validate_terminal_profile
from retry_audit import FIELDS, compare, extrema, generate, joined, main, manifest, selection, verdict

HERE = Path(__file__).resolve().parent


class ReportFormats(unittest.TestCase):
    def test_xml_dialects(self):
        xml = """<testsuites xmlns="urn:junit"><testsuite hostname="env"><testsuite>
          <testcase name="1"/><testcase name="2"><skipped/></testcase>
          <testcase name="3"><flakyFailure/></testcase><testcase name="4"><flakyError/></testcase>
          <testcase name="5"><failure/><rerunFailure/></testcase>
          <testcase name="6"><error/><rerunError/></testcase><testcase name="7"><rerunError/></testcase>
          <testcase name="8"><skipped/><failure/></testcase><testcase name="9" status="notrun"/>
          <testcase name="10"><system-out>failed on retry 1</system-out></testcase>
          <testcase name="11"><unknown/></testcase><testcase name="12"><failure/><flakyError/></testcase>
          </testsuite></testsuite></testsuites>"""
        for fmt, expected in {
            "junit": [UNKNOWN] * 12,
            "junit-terminal": [Outcome(False, None), *([UNKNOWN] * 8), Outcome(False, None), UNKNOWN, UNKNOWN],
            "surefire": [Outcome(False, False), UNKNOWN, Outcome(False, True), Outcome(False, True),
                         Outcome(True, True), Outcome(True, True), UNKNOWN, UNKNOWN, UNKNOWN,
                         Outcome(False, False), UNKNOWN, UNKNOWN],
        }.items():
            rows = read_rows(xml, fmt, "unexpected")
            self.assertEqual(list(rows.values()), expected)
            self.assertTrue(all(k[0] == "env" for k in rows))

    def test_generic_serial_retry_and_expected_failures(self):
        # A serial sibling can trigger a rerun even after this case satisfied its expectation.
        for elements, expected, statuses, truth in [
                ("<flakyFailure/>", "failed", ["failed", "failed"], Outcome(False, False)),
                ("<properties/>", "failed", ["passed", "failed"], Outcome(False, True)),
                ("", "passed", ["passed", "failed"], Outcome(True, True)),
                ("<failure/>", "passed", ["failed", "skipped"], Outcome(None, True))]:
            key = ("", "", "serial")
            xml = f'<testsuite><testcase name="serial">{elements}</testcase></testsuite>'
            bare = read_rows(xml, "junit", "unexpected")
            self.assertEqual(bare[key], UNKNOWN)
            attempts = [dict(retry=i, status=s) for i, s in enumerate(statuses)]
            rich = playwright_outcome(dict(expectedStatus=expected, results=attempts), "unexpected")
            self.assertEqual(joined(bare, {key:rich})[key], truth)

    def test_terminal_profile_prerequisites(self):
        key = ("", "", "a")
        for child, terminal in [("", False), ("<failure/>", True), ("<error/>", True)]:
            xml = f'<testsuite><testcase name="a">{child}</testcase></testsuite>'
            base = read_rows(xml, "junit-terminal", "unexpected")
            self.assertEqual(base[key], Outcome(terminal, True if terminal else None))
            ledger = {key: dict(matched="True", consistent="True", expected="passed")}
            self.assertEqual(validate_terminal_profile(base, {key:Outcome(terminal, True, "passed")}, ledger), 1)
            for bad in (Outcome(None, True, "passed"), Outcome(not terminal, True, "passed"),
                        Outcome(terminal, True, "failed")):
                with self.assertRaises(ValueError):
                    validate_terminal_profile(base, {key:bad}, ledger)
        for child in ("<flakyFailure/>", "<error/><rerunFailure/>", "<properties/>"):
            xml = f'<testsuite><testcase name="a">{child}</testcase></testsuite>'
            self.assertEqual(read_rows(xml, "junit-terminal", "unexpected")[key], UNKNOWN)
        for case in ('<testcase name="a"><x:failure/></testcase>', '<testcase name="a" x:result="aborted"/>'):
            xml = f'<testsuite xmlns:x="urn:other">{case}</testsuite>'
            for fmt in ("junit-terminal", "surefire"):
                self.assertEqual(read_rows(xml, fmt, "unexpected")[key], UNKNOWN)

    def test_partial_playwright_never_certifies_missing_suffix(self):
        for target in ("native", "unexpected"):
            for sequence, truth in [
                ([], UNKNOWN), (["passed"], UNKNOWN), (["failed"], Outcome(None, True)),
                (["failed", "passed"], Outcome(None, True)), (["passed", "passed"], UNKNOWN)
            ]:
                test = dict(projectName="", expectedStatus="passed",
                            results=[dict(retry=i, status=s) for i, s in enumerate(sequence)])
                report = {"suites":[{"specs":[dict(file="f", title="a", tests=[test])]}]}
                rows = read_rows(json.dumps(report), "playwright-partial", target)
                self.assertEqual(rows[("", "f", "a")], truth)
        test = dict(expectedStatus="passed", results=[dict(retry=0, status="failed"), None])
        self.assertEqual(playwright_outcome(test, "unexpected"), Outcome(None, True))

    def test_join_partial_bits_and_expected_status(self):
        self.assertEqual(joined({1:Outcome(False, None)}, {1:Outcome(None, True)})[1], Outcome(False, True))
        for left, right in [(Outcome(True, None), Outcome(None, False)),
                            (Outcome(False, None, "passed"), Outcome(False, False, "failed"))]:
            with self.assertRaisesRegex(ValueError, "disagree"):
                joined({1:left}, {1:right})

    def test_playwright_sequence(self):
        def evaluate(entries, expected="passed", target="unexpected"):
            test = {"expectedStatus": expected, "results": [dict(retry=i, status=s) for i, s in entries]}
            return playwright_outcome(test, target)
        self.assertEqual(evaluate([(0, "timedOut"), (1, "passed")]), Outcome(False, True))
        self.assertEqual(evaluate([(0, "failed")], "failed"), Outcome(False, False))
        self.assertEqual(evaluate([(0, "failed")], "failed", "native"), Outcome(True, True))
        self.assertEqual(evaluate([(0, "passed")], "failed"), Outcome(True, True))
        self.assertEqual(evaluate([(0, "passed")], None), UNKNOWN)
        self.assertEqual(evaluate([(0, "passed")], None, "native"), Outcome(False, False))
        for sequence in ([], [(1, "passed")], [(True, "passed")], [(0, "passed"), (0, "passed")],
                         [(0, "interrupted")], [(0, "new-status")], [(0, "skipped")]):
            self.assertEqual(evaluate(sequence), UNKNOWN)
        self.assertEqual(evaluate([(0, "skipped"), (1, "passed")]), Outcome(False, None))
        self.assertEqual(evaluate([(1, "failed"), (0, "passed")]), Outcome(None, True))
        self.assertEqual(evaluate([(0, "failed"), (1, "skipped")]), Outcome(None, True))
        self.assertEqual(playwright_outcome({"status":"flaky"}, "native"), UNKNOWN)

    def test_identity_and_shape(self):
        for xml in ('<testsuite><testcase name="x"/><testcase name="x"/></testsuite>',
                    '<testsuite><testcase/></testsuite>', '<other/>'):
            with self.assertRaises(ValueError):
                read_rows(xml, "junit", "unexpected")
        for raw in ('{"suites":{},"suites":[]}', '{}', '{"suites":42}'):
            with self.assertRaises(ValueError):
                read_rows(raw, "playwright", "unexpected")
        raw = {"suites":[{"title":"file","suites":[{"title":"nested","specs":[
            {"file":"f", "title":"same", "tests":[{"projectName":"A"},{"projectName":"B"}]}]}]}]}
        self.assertEqual(set(read_rows(json.dumps(raw), "playwright", "native")), {
            ("A", "f", "nested › same"), ("B", "f", "nested › same")})


class Bounds(unittest.TestCase):
    def test_count_extrema_against_every_completion(self):
        for n in range(7):
            for w in itertools.combinations_with_replacement((-1, 0, 1), n):
                scores = [[] for _ in range(n + 1)]
                for bits in itertools.product((0, 1), repeat=n):
                    scores[sum(bits)].append(sum(a*b for a, b in zip(w, bits)))
                for l in range(n + 1):
                    for h in range(l, n + 1):
                        possible = [s for cell in scores[l:h+1] for s in cell]
                        self.assertEqual(extrema(Counter(w), l, h), (min(possible), max(possible)))

    def test_decision(self):
        self.assertEqual([verdict(r, 2) for r in [(2, 3), (-4, -2), (0, 0), (-1, 1), (1, 2)]],
                         ["A","B","tie","within_margin","undetermined"])


class Workflow(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        for f in (HERE/"examples").iterdir():
            shutil.copyfile(f, self.root/f.name)
        self.m = self.root/"manifest.json"
        self.target, self.reports = manifest(self.m)
        self.a, self.b = (selection(self.root/(name+".csv")) for name in ("a", "b"))

    def run_compare(self, **args):
        return compare(self.target, self.reports, self.a, self.b, **args)

    def field(self, kind):
        path = self.root/"field.json"
        path.write_text(json.dumps(generate(self.target, self.reports, kind)))
        return path

    def test_stages(self):
        base = self.run_compare()
        self.assertEqual(base["terminal"], [1,1])
        self.assertEqual(base["ever"], [-1,2])
        self.assertEqual(base["next_file"]["report"], "browser")
        for kind, score in (("presence", [-1,2]), ("count",[0,2]), ("indices",[2,2])):
            path = self.field(kind)
            reduced = self.run_compare(meta_path=path)
            self.assertEqual(reduced["ever"], score)
            self.assertEqual(reduced["rich_bytes"], 0)
            self.assertEqual(self.run_compare(meta_path=path, opened=["browser"])["ever"], [2,2])
        self.assertEqual(self.run_compare(margin=4)["next_file"], None)
        self.assertEqual(self.run_compare(opened=["browser"])["verdict"], "A")

    def test_generic_inventory_with_rich_and_old_sidecar(self):
        config = json.loads(self.m.read_text())
        config["reports"][0]["base"]["format"] = "junit"
        self.m.write_text(json.dumps(config))
        self.target, self.reports = manifest(self.m)
        for target in ("unexpected", "native"):
            result = compare(target, self.reports, self.a, self.b)
            self.assertEqual(result["terminal"], [-2, 2])
            self.assertEqual(result["ever"], [-2, 2])
            self.assertEqual(compare(target, self.reports, self.a, self.b, opened=["browser"])["ever"], [2,2])
        path = self.field("count")
        payload = json.loads(path.read_text())
        self.assertEqual(payload["reports"]["browser"]["value"], 0)
        self.assertEqual(self.run_compare(meta_path=path)["ever"], [-2, 2])
        payload["schema"] = "retry-audit/1"
        path.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError, "schema"):
            self.run_compare(meta_path=path)

    def test_missing_and_shared_identity(self):
        key = ("chromium","cart.spec.ts","absent")
        self.a["browser"].add(key)
        self.b["browser"].add(key)
        self.assertEqual(self.run_compare()["ever"], [-1,2])
        self.b["browser"].remove(key)
        self.b["browser"].add(("", "", "different"))
        result = self.run_compare(opened=["browser"])
        self.assertEqual(result["ever"], [1,3])
        self.assertEqual(result["reports"][0]["missing_selection_ids"], 2)
        self.a["browser"].add(("", "", "third"))
        with self.assertRaisesRegex(ValueError, "equal numbers"):
            self.run_compare()

    def test_unmatched_and_partial_rich(self):
        path = self.root/"browser.json"
        report = json.loads(path.read_text())
        report["suites"][0]["specs"].pop(1)  # remove A's actual recovery
        report["suites"][0]["specs"][1]["tests"][0]["results"] = [{"retry": 1, "status": "passed"}]
        path.write_text(json.dumps(report))
        for kind in ("indices", "count", "presence"):
            p = self.field(kind)
            self.assertEqual(json.loads(p.read_text())["reports"]["browser"]["unresolved"], [1,2])
            self.assertEqual(self.run_compare(meta_path=p)["ever"], [0,2])
        self.assertEqual(self.run_compare(opened=["browser"])["reports"][0]["base_only_on_join"], 1)

    def test_prefix_only_rich_file_and_metadata(self):
        config = json.loads(self.m.read_text())
        config["reports"][0]["rich"]["format"] = "playwright-partial"
        self.m.write_text(json.dumps(config))
        self.target, self.reports = manifest(self.m)
        path = self.root/"browser.json"
        data = json.loads(path.read_text())
        # The first failing attempt survives, the final recovery is missing.
        data["suites"][0]["specs"][1]["tests"][0]["results"].pop()
        path.write_text(json.dumps(data))
        self.assertEqual(self.run_compare(opened=["browser"])["terminal"], [1,1])
        self.assertEqual(self.run_compare(opened=["browser"])["ever"], [0,2])
        for kind in ("presence", "count", "indices"):
            field = self.field(kind)
            self.assertEqual(json.loads(field.read_text())["reports"]["browser"]["unresolved"], [2,3,4])
            self.assertEqual(self.run_compare(meta_path=field)["ever"], [0,2])
            self.assertEqual(self.run_compare(meta_path=field, opened=["browser"])["ever"], [0,2])

    def test_visible_expectation_conflict_rejected_even_when_bits_agree(self):
        path = self.root/"browser.json"
        data = json.loads(path.read_text())
        test = data["suites"][0]["specs"][2]["tests"][0]
        test.update(expectedStatus="failed", results=[{"retry":0, "status":"failed"}])
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "expected statuses disagree"):
            self.run_compare(opened=["browser"])
        with self.assertRaisesRegex(ValueError, "expected statuses disagree"):
            self.field("indices")

    def test_reject_bad_sidecar(self):
        for kind, bad in (("indices", [1,1]), ("indices", [0]), ("indices", [True]),
                          ("count", 5), ("count", False), ("presence", 1)):
            p = self.field(kind)
            d = json.loads(p.read_text())
            d["reports"]["browser"]["value"] = bad
            p.write_text(json.dumps(d))
            with self.assertRaises(ValueError):
                self.run_compare(meta_path=p)
        p = self.field("indices")
        (self.root/"browser.xml").write_text((self.root/"browser.xml").read_text()+"\n")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.run_compare(meta_path=p)

    def test_no_implicit_rich_open_and_digest_check(self):
        path = self.field("indices")
        rich = self.root/"browser.json"
        rich.unlink()
        self.assertEqual(self.run_compare(meta_path=path)["ever"], [2,2])
        self.assertEqual(self.run_compare()["unpriced_reports"], ["browser"])
        rich.write_text('{"suites":[]}')
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.run_compare(meta_path=path, opened=["browser"])

    def test_next_file_compares_width_per_byte(self):
        specs = json.loads(self.m.read_text())
        first = specs["reports"][0]
        first["cost_bytes"] = 30
        specs["reports"].append(dict(first, id="second", cost_bytes=20))
        self.m.write_text(json.dumps(specs))
        self.target, self.reports = manifest(self.m)
        self.a["second"] = set(self.a["browser"])
        self.b["second"] = set(self.b["browser"])
        result = self.run_compare()
        self.assertEqual(result["next_file"]["report"], "second")
        self.assertEqual(result["next_file"]["potential_width_reduction"], 3)
        self.assertEqual(self.run_compare(opened=["second"])["verdict"], "A")
        specs["reports"][-1]["cost_bytes"] = 30
        self.m.write_text(json.dumps(specs))
        self.target, self.reports = manifest(self.m)
        self.assertEqual(self.run_compare()["next_file"]["report"], "browser")

    def test_mismatched_field_and_producer_pin(self):
        path = self.field("count")
        data = json.loads(path.read_text())
        data["reports"]["browser"]["value"] = 2
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "metadata disagrees"):
            self.run_compare(meta_path=path, opened=["browser"])
        config = json.loads(self.m.read_text())
        config["reports"][0]["rich"]["sha256"] = "f"*64
        self.m.write_text(json.dumps(config))
        self.target, self.reports = manifest(self.m)
        with self.assertRaisesRegex(ValueError, "metadata rich SHA-256"):
            self.run_compare(meta_path=path)

    def test_manifest_and_outcome_conflicts(self):
        m = json.loads(self.m.read_text())
        m["target"] = "native"
        self.m.write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError, "native"):
            manifest(self.m)
        rich = self.root/"browser.json"
        rich.write_text(rich.read_text().replace('"retry":0,"status":"failed"', '"retry":0,"status":"passed"', 1))
        with self.assertRaisesRegex(ValueError, "disagree"):
            self.run_compare(opened=["browser"])

    def test_inventory_and_command_lines(self):
        out = StringIO()
        with redirect_stdout(out):
            main(["inventory", str(self.m)])
        self.assertEqual(next(csv.reader(StringIO(out.getvalue()))), list(FIELDS))
        self.assertEqual(len(out.getvalue().splitlines()), 9)
        cmd = [sys.executable, str(HERE/"retry_audit.py"), "compare", str(self.m),
               "--a", str(self.root/"a.csv"), "--b", str(self.root/"b.csv"), "--json"]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["ever"], [-1,2])
        (self.root/"b.csv").write_text("report,context,class,name\nbrowser,,,x\nbrowser,,,x\n")
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate selected identity", result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
