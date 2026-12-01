"""Structured test outcomes for retry_audit. None means the bit is unresolved."""
import json
from dataclasses import dataclass, field
from typing import Optional
from xml.etree import ElementTree as ET


@dataclass(frozen=True)
class Outcome:
    terminal: Optional[bool] = None
    ever: Optional[bool] = None
    expected_status: Optional[str] = field(default=None, compare=False, repr=False)


UNKNOWN = Outcome()
PLAYWRIGHT = {"playwright", "playwright-partial"}
FORMATS = {"junit", "junit-terminal", "surefire"} | PLAYWRIGHT
BINARY = {"passed", "failed", "timedOut"}
FLAKY = {"flakyFailure", "flakyError"}
RERUN = {"rerunFailure", "rerunError"}
FAIL = {"failure", "error"}


def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"duplicate JSON key {k!r}")
        obj[k] = v
    return obj


def load_json(content):
    return json.loads(content, object_pairs_hook=unique_object)


def string(value, field, allow_empty=False):
    if not isinstance(value, str) or (not value and not allow_empty):
        raise ValueError(f"missing or invalid {field}")
    return value


def items(obj, key, optional=False):
    if not isinstance(obj, dict):
        raise ValueError(f"expected object containing {key!r}")
    value = obj.get(key, [] if optional else None)
    if not isinstance(value, list):
        raise ValueError(f"expected array at {key!r}")
    return value


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def xml_outcome(case, fmt):
    if fmt == "junit":
        return UNKNOWN  # Generic XML identifies the row but specifies no attempt semantics.
    namespace = case.tag.rpartition("}")[0]
    if any(child.tag.rpartition("}")[0] != namespace for child in case):
        return UNKNOWN
    tags = {local_name(child.tag) for child in case}
    # Emitter-defined status/result attributes can override an empty test case.
    if any(local_name(name) in {"status", "result"} for name in case.attrib):
        return UNKNOWN
    if "skipped" in tags or tags - (FAIL | FLAKY | RERUN | {"system-out", "system-err", "properties"}):
        return UNKNOWN
    if fmt == "junit-terminal":
        # This opt-in contract covers only ordinary expected-pass cases and terminal markers.
        if tags & (FLAKY | RERUN | {"properties"}):
            return UNKNOWN
        failed = bool(tags & FAIL)
        return Outcome(failed, True if failed else None, "passed")
    if FLAKY & tags:
        return UNKNOWN if (FAIL | RERUN) & tags else Outcome(False, True)
    if FAIL & tags:
        return Outcome(True, True)
    if RERUN & tags:
        return UNKNOWN  # Original Surefire records the first failure as well.
    return Outcome(False, False)


def xml_rows(raw, fmt):
    root = ET.fromstring(raw)
    if local_name(root.tag) not in {"testsuite", "testsuites"}:
        raise ValueError("expected a JUnit testsuite or testsuites document")

    def visit(suite, context):
        context = suite.get("hostname", context)
        for child in suite:
            tag = local_name(child.tag)
            if tag in {"testsuite", "testsuites"}:
                yield from visit(child, context)
            if tag == "testcase":
                name = string(child.get("name"), "testcase name")
                yield (context, child.get("classname", ""), name), xml_outcome(child, fmt)

    yield from visit(root, "")


def playwright_outcome(test, target, complete=True):
    expected = test.get("expectedStatus")
    expectation = expected if target == "unexpected" and isinstance(expected, str) else None
    results = test.get("results")
    if not isinstance(results, list) or not results:
        return Outcome(expected_status=expectation)

    def bit(status):
        if not isinstance(status, str) or status not in BINARY:
            return None
        if target == "native":
            return status != "passed"
        if isinstance(expected, str) and expected in BINARY:
            return status != expected
        return None

    bits = [bit(r.get("status")) if isinstance(r, dict) else None for r in results]
    through_final = complete and all(isinstance(r, dict) and type(r.get("retry")) is int
                                     and r["retry"] == i for i, r in enumerate(results))
    terminal = bits[-1] if through_final else None
    ever = True if True in bits else False if through_final and None not in bits else None
    return Outcome(terminal, ever, expectation)


def playwright_rows(raw, target, complete):
    def visit(suite, parents):
        for spec in items(suite, "specs", optional=True):
            if not isinstance(spec, dict):
                raise ValueError("invalid Playwright spec")
            title = string(spec.get("title"), "spec title")
            source = string(spec.get("file"), "spec file")
            for test in items(spec, "tests"):
                if not isinstance(test, dict):
                    raise ValueError("invalid Playwright test")
                project = string(test.get("projectName"), "projectName", allow_empty=True)
                yield (project, source, " › ".join((*parents, title))), playwright_outcome(test, target, complete)
        for child in items(suite, "suites", optional=True):
            if not isinstance(child, dict):
                raise ValueError("invalid Playwright child suite")
            yield from visit(child, (*parents, string(child.get("title"), "suite title")))

    for suite in items(load_json(raw), "suites"):
        yield from visit(suite, ())


def read_rows(raw, fmt, target):
    if fmt not in FORMATS:
        raise ValueError(f"unknown report format {fmt!r}")
    if fmt == "junit-terminal" and target != "unexpected":
        raise ValueError("junit-terminal requires the unexpected target")
    stream = playwright_rows(raw, target, fmt == "playwright") if fmt in PLAYWRIGHT else xml_rows(raw, fmt)
    rows = {}
    for key, outcome in stream:
        if key in rows:
            raise ValueError(f"ambiguous duplicate test identity {key!r}; split repeated instances upstream")
        rows[key] = outcome
    return rows
