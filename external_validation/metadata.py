"""Record immutable producer sources and clocks. Run after initial receipt collection."""

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from urllib.parse import unquote
from fetch import HERE, get

GITILES = "https://chromium.googlesource.com/chromium/src/+/"
WEBKIT = "https://raw.githubusercontent.com/WebKit/WebKit/"
CR_PATHS = (
    "docs/testing/json_test_results_format.md",
    "third_party/blink/tools/blinkpy/web_tests/models/test_run_results.py",
)
WK_PATHS = tuple(
    "Tools/Scripts/webkitpy/" + p
    for p in (
        "layout_tests/models/test_run_results.py",
        "layout_tests/controllers/manager.py",
        "port/base.py",
        "port/gtk.py",
        "port/glib.py",
        "layout_tests/run_webkit_tests.py",
    )
)


def revise(r):
    if r["project"] == "Chromium":
        url = (
            r["files"][0]["url"]
            .split("?", 1)[0]
            .replace("layout-test-results.zip", "layout-test-results/LAST_CHANGE")
        )
        sha = get(url)[0].decode().strip()
        url2 = GITILES + sha + "?format=TEXT"
        raw = base64.b64decode(get(url2)[0])
        assert (
            hashlib.sha1(b"commit " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            == sha
        )
        committer = next(
            line for line in raw.splitlines() if line.startswith(b"committer ")
        )
        r.update(
            revision_sha=sha,
            revision_source=url,
            timing_source=url2,
            started=int(committer.rsplit(b" ", 2)[1]),
        )
    else:
        ident = unquote(r["files"][0]["url"].split("/")[-2]).split(" ")[0]
        url = "https://commits.webkit.org/" + ident + "/json"
        doc = json.loads(get(url)[0])
        assert doc["identifier"] == ident
        r.update(revision_sha=doc["hash"], revision_source=url)
    return r


def source(item):
    p, r = item
    if r["project"] == "Chromium":
        url = GITILES + r["revision_sha"] + "/" + p + "?format=TEXT"
        data = base64.b64decode(get(url)[0])
    else:
        url = WEBKIT + r["revision_sha"] + "/" + p
        data = get(url)[0]
    return dict(
        project=r["project"],
        build=r["build"],
        path=p,
        url=url,
        sha256=hashlib.sha256(data).hexdigest(),
    )


if __name__ == "__main__":
    p = HERE / "sources.json"
    records = json.loads(p.read_text())
    with ThreadPoolExecutor(max_workers=4) as ex:
        revised = list(ex.map(revise, records))
    p.write_text(json.dumps(revised, indent=2) + "\n")
    # Endpoint sources are checks on format interpretation. Source identity hashes
    # for all in-window checkout revisions remain in the main report manifest.
    jobs = []
    for proj in ("Chromium", "WebKit"):
        frame = [r for r in revised if r["project"] == proj]
        for r in (frame[0], frame[-1]):
            jobs.extend((p, r) for p in (CR_PATHS if proj == "Chromium" else WK_PATHS))
    with ThreadPoolExecutor(max_workers=3) as ex:
        src = list(ex.map(source, jobs))
    (HERE / "producer_sources.json").write_text(json.dumps(src, indent=2) + "\n")
