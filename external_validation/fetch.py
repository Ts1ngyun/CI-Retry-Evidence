"""Retrieve the registered Chromium and WebKit reports. Standard library, Python >=3.9."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
import hashlib
import io
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.parse import unquote
from urllib.request import Request, urlopen
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
WEB = "https://build.webkit.org/results/GTK-Linux-64-bit-Release-Tests/"
API = "https://build.webkit.org/api/v2"
GCS = "https://storage.googleapis.com/chromium-layout-test-archives/"


def get(url, headers=None):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers=headers or {}), timeout=50) as response:
                if headers and "Range" in headers and response.status != 206:
                    raise ValueError("Server ignored the bounded read")
                return response.read(), response.headers
        except (HTTPError, OSError) as error:
            if isinstance(error, HTTPError) and error.code in {401, 403, 404, 410}:
                raise
            if attempt == 2:
                raise
            time.sleep(2**attempt)


class RemoteZip(io.RawIOBase):
    """Seekable byte ranges, pinned to an immutable GCS object generation."""

    def __init__(self, url):
        _, self.headers = get(url, {"Range": "bytes=0-0"})
        self.url = (
            url
            if "?generation=" in url
            else url + "?generation=" + self.headers["x-goog-generation"]
        )
        self.size = int(self.headers["Content-Range"].split("/")[-1])
        self.pos = 0

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        return self.pos

    def read(self, n=-1):
        stop = self.size if n < 0 else min(self.size, self.pos + n)
        if stop <= self.pos:
            return b""
        data, _ = get(self.url, {"Range": f"bytes={self.pos}-{stop - 1}"})
        if len(data) != stop - self.pos:
            raise ValueError("Range returned unexpected length")
        self.pos = stop
        return data


def store(root, name, data, url):
    (root / name).write_bytes(data)
    return dict(
        name=name, url=url, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()
    )


def obtain(task):
    project, number, path, root = task
    local = root / project / str(number)
    local.mkdir(parents=True, exist_ok=True)
    marker = local / "sources.json"
    if marker.exists():
        return json.loads(marker.read_text())
    common = dict(project=project, build=number)
    if path is None:
        return dict(**common, unavailable="no matching archive directory")
    try:
        if project == "Chromium":
            remote = RemoteZip(path)
            with ZipFile(remote) as archive:
                members = [
                    n
                    for n in archive.namelist()
                    if n.split("/")[-1] == "full_results.json"
                ]
                if len(members) != 1:
                    return dict(
                        **common,
                        unavailable="archive contains %d matching reports"
                        % len(members),
                        url=path,
                    )
                body = archive.read(members[0])
            files = [store(local, "full_results.json", body, remote.url)]
            files[0]["member"] = members[0]
            result = dict(
                **common,
                files=files,
                available=int(
                    parsedate_to_datetime(remote.headers["Last-Modified"]).timestamp()
                ),
            )
        else:
            files = []
            for name in ("full_results.json", "stats.json"):
                data, head = get(path + name)
                files.append(store(local, name, data, path + name))
                files[-1]["last_modified"] = int(
                    parsedate_to_datetime(head["Last-Modified"]).timestamp()
                )
            url = f"{API}/builders/GTK-Linux-64-bit-Release-Tests/builds/{number}"
            info = json.loads(get(url)[0])["builds"][0]
            steps = json.loads(get(f"{API}/builds/{info['buildid']}/steps")[0])["steps"]
            (step,) = [s for s in steps if s["name"] == "layout-test"]
            logs = json.loads(get(f"{API}/steps/{step['stepid']}/logs")[0])["logs"]
            (log,) = [l for l in logs if l["name"] == "stdio"]
            command_url = f"{API}/logs/{log['logid']}/contents?offset=0&limit=1"
            command = json.loads(get(command_url)[0])["logchunks"][0][
                "content"
            ].splitlines()[0]
            if "run-webkit-tests " not in command or any(
                flag in command for flag in ("--repeat-each", "--iterations")
            ):
                raise ValueError("Unverified ordinary-run command for %s" % number)
            result = dict(
                **common,
                files=files,
                started=info["started_at"],
                available=max(
                    [info["complete_at"]] + [r["last_modified"] for r in files]
                ),
                timing_source=url,
                command_source=command_url,
                command_sha256=hashlib.sha256(command.encode()).hexdigest(),
            )
    except HTTPError as error:
        if error.code not in (404, 410):
            raise
        result = dict(**common, unavailable=f"HTTP {error.code}", url=error.url)
    marker.write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument(
        "--create-manifest",
        action="store_true",
        help="Write the initial source receipt rather than verify it.",
    )
    args = p.parse_args()
    pinned = HERE / "sources.json"
    if args.create_manifest:
        index = get(WEB)[0].decode()
        entries = {}
        for name in re.findall(r'href="([^"]+/)"', index):
            tail = re.fullmatch(r"\d+@main \((\d+)\)/", unquote(name))
            if tail:
                entries[int(tail[1])] = WEB + name
        tasks = [
            (
                "Chromium",
                i,
                f"{GCS}Linux_Tests/{i}/blink_web_tests/layout-test-results.zip",
                args.cache,
            )
            for i in range(100000, 100020)
        ]
        tasks += [
            ("WebKit", i, entries.get(i), args.cache) for i in range(28763, 28783)
        ]
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(obtain, tasks))
        pinned.write_text(json.dumps(results, indent=2) + "\n")
        print("Wrote", pinned)
        return

    # A pinned WebKit report outlives many builder index entries. Do not rediscover
    # the index or query mutable metadata during ordinary verification.
    def replay(record):
        if "files" not in record:
            return
        local = args.cache / record["project"] / str(record["build"])
        local.mkdir(parents=True, exist_ok=True)
        for item in record["files"]:
            path = local / item["name"]
            if not path.exists():
                if "member" in item:
                    remote = RemoteZip(item["url"])
                    with ZipFile(remote) as archive:
                        body = archive.read(item["member"])
                else:
                    body = get(item["url"])[0]
                if hashlib.sha256(body).hexdigest() != item["sha256"]:
                    raise ValueError("Changed upstream object " + item["url"])
                path.write_bytes(body)
            if hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError("Invalid cache " + str(path))

    records = json.loads(pinned.read_text())
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(replay, records))
    print("Verified downloaded report hashes")


if __name__ == "__main__":
    main()
