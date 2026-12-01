"""Run a synthetic, browser-free Playwright reporter control in a temporary npm project."""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree


SOURCE = Path(__file__).resolve().parent
CONFIG = {
    "workers": 1,
    "retries": 1,
    "reporter": [
        ["junit", {"outputFile": "default.xml"}],
        ["junit", {"outputFile": "retry.xml", "includeRetries": True}],
        ["junit", {"outputFile": "filtered.xml", "onlyFailures": True}],
        ["json", {"outputFile": "rich.json"}],
    ],
}


def check_equal(description, observed, expected):
    if observed != expected:
        raise ValueError(f"{description}\nExpected {expected!r}\nObserved {observed!r}")


def xml_children(path):
    cases = ElementTree.parse(path).findall(".//testcase")
    result = {}
    for case in cases:
        name = case.attrib["name"]
        if name in result:
            raise ValueError(f"duplicate testcase {name}")
        result[name] = sorted(child.tag for child in case if child.tag not in {"system-out", "system-err"})
    return result


def check_version(version, expected, offline):
    with tempfile.TemporaryDirectory(prefix="retry-reporter-control-") as dirname:
        work = Path(dirname)
        (work / "package.json").write_text('{"name":"retry-reporter-control","version":"1.0.0","private":true}')
        install = ["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund", "--fetch-retries=1"]
        if offline:
            install.append("--offline")
        subprocess.run(install + [f"@playwright/test@{version}"], cwd=work, check=True, timeout=180)
        lock = json.loads((work / "package-lock.json").read_text())["packages"]
        for name in ("@playwright/test", "playwright", "playwright-core"):
            check_equal(name, lock[f"node_modules/{name}"]["version"], version)
        check_equal("test package integrity", lock["node_modules/@playwright/test"]["integrity"],
                    expected["versions"][version]["test_package_integrity"])

        shutil.copyfile(SOURCE / "control.spec.js", work / "control.spec.js")
        (work / "playwright.config.js").write_text("module.exports = " + json.dumps(CONFIG))
        # Use the local entry point so there is no implicit npx installation.
        run = subprocess.run(["node", "node_modules/@playwright/test/cli.js", "test"], cwd=work,
                             capture_output=True, text=True, timeout=120)
        if run.returncode != 1 or not (work / "rich.json").exists():
            raise RuntimeError(f"unexpected runner result {run.returncode}\n{run.stdout}\n{run.stderr}")
        report = json.loads((work / "rich.json").read_text())
        outcomes = {}
        for suite in report["suites"]:
            for spec in suite["specs"]:
                test, = spec["tests"]
                outcomes[spec["title"]] = [test["expectedStatus"], test["status"],
                                           [attempt["status"] for attempt in test["results"]]]
        check_equal("JSON", outcomes, expected["json_results"])
        for filename, key in [("default", "default_xml"), ("retry", "retry_xml"),
                              ("filtered", expected["versions"][version]["filtered_xml"])]:
            check_equal(filename, xml_children(work / f"{filename}.xml"), expected[key])
        print(f"Playwright {version} reproduced the five JSON histories and all three XML configurations")


if __name__ == "__main__":
    expected = json.loads((SOURCE / "expected.json").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="use the existing npm cache")
    parser.add_argument("--version", choices=list(expected["versions"]), help="check one version")
    args = parser.parse_args()
    for version in [args.version] if args.version else expected["versions"]:
        check_version(version, expected, args.offline)
