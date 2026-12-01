# Audit two CI test selections

Given two lists A and B from the same CI run or collection of jobs, `retry_audit.py` answers “Which list captured more tests that failed on at least one attempt?” A test counts once even if it failed three times. The CLI reports the tight lower and upper difference allowed by the supplied evidence. A positive lower endpoint certifies A. A negative upper endpoint certifies B. Python 3.9+ and the standard library suffice. [中文速查](README.zh-CN.md)

## Try it

Run from the artifact root. In the synthetic browser report, every test expects a pass and the XML failure marker encodes its final attempt. The example manifest declares this fixture-specific contract as `junit-terminal`.

```sh
cd tool/examples
python3 ../retry_audit.py inventory manifest.json
python3 ../retry_audit.py compare manifest.json --a a.csv --b b.csv
python3 ../retry_audit.py compare manifest.json --a a.csv --b b.csv --open browser
```

Both lists contain three tests. The common Inventory test cancels. A captures one more terminal failure, but the XML leaves the ever-failed difference between −1 and 2. The suggested browser JSON shows that A's remove test timed out and passed on its retry. The ever-failed difference is exactly 2.

A CI producer can emit one small metadata file and retain the detailed report separately.

```sh
tmp=$(mktemp -d)
python3 ../retry_audit.py metadata manifest.json --kind count > "$tmp/count.json"
python3 ../retry_audit.py compare manifest.json --a a.csv --b b.csv --metadata "$tmp/count.json"
python3 ../retry_audit.py metadata manifest.json --kind indices > "$tmp/indices.json"
python3 ../retry_audit.py compare manifest.json --a a.csv --b b.csv --metadata "$tmp/indices.json" --json
```

The count narrows the example to [0, 2]. The positions certify [2, 2] with zero rich-report reads during the query. Generating either file reads both source reports. The command writes metadata to standard output and emits an error to standard error on invalid input. A completed comparison exits 0 for every verdict. Use `--json` to consume the verdict in another program. Input errors exit 2.

## Bring a report and two lists

1. Choose a distinct report ID for each job or shard. A `base` is required and a `rich` report is optional. Both take `format` and `path`. For an XML producer with unverified outcome semantics, set `"format": "junit"`. Paths resolve against the manifest directory. Each reference can also specify the lowercase SHA-256 of its original bytes. Optional positive `cost_bytes` per job sets the rich file's fetch cost. The default is its filesystem byte length when available. [Example manifest](examples/manifest.json)
2. Run `inventory` to export exact identities and supply the two actual selections in that CSV layout. Keep the header `report,context,class,name`. Generic XML uses the enclosing suite's hostname, the case's classname and its name. Playwright JSON uses projectName, spec.file and the nested suite titles plus spec title joined with ` › `. Quoted CSV fields can contain commas or newlines. The combined population can span multiple files. A and B must select the same number of instances in total.
3. Run `compare`. With `--open REPORT_ID`, the tool reads that rich report and checks all overlapping known outcome bits. Repeat the option to retain earlier reads in the same query. Use `--open-all` to read all configured rich files. A disagreement aborts the comparison and identifies the conflicting row. `--margin 3` requires at least three additional captured failures for a material win. `within_margin` means every feasible difference lies strictly inside that margin. The ordinary winner and the margin decision are reported separately.

The JSON gives report-specific terminal and ever-failed bounds, distinct unmatched selected identities, unknown rows before metadata, actual input report byte lengths and the suggested file. Report byte totals exclude lists, manifest, metadata, process startup and filesystem overhead. A declared cost changes the suggestion only.

## Outcome and identity contracts

| Input | Interpretation |
|---|---|
| `junit` | Inventory only for either target. Each test identity enters the bounds with both bits unknown, including cases carrying failure, error or retry tags. Opening a joined rich report can resolve the bits. |
| `junit-terminal` | Opt-in for verified expected-pass rows under the `unexpected` target. The producer must guarantee that an ordinary direct failure/error represents a final-attempt mismatch and its absence represents a final pass. A terminal failure proves ever-failed. A pass leaves earlier attempts open. Retry or properties children fall outside this profile. |
| `surefire` | Original Maven Surefire XML preserving its retry extensions. A clean case establishes that the reported run had no failure. A flakyFailure/flakyError records recovery. A failure/error with rerunFailure/rerunError records persistent failure. A lone rerun marker is outside the documented shape. Use `junit` for converted or stripped reports. [Surefire retry semantics](https://maven.apache.org/surefire/maven-surefire-plugin/examples/rerun-failing-tests.html) |
| `playwright` | Full JSON histories through their final attempts. The default `target: unexpected` compares each passed/failed/timedOut status with the report's declared expected status in the same set. For `target: native`, failed and timedOut are failures even if expected. [Playwright JSON reporter](https://github.com/microsoft/playwright/blob/v1.59.1/packages/playwright/src/reporters/json.ts) · [TestResult](https://playwright.dev/docs/api/class-testresult) |
| `playwright-partial` | Use when a run or export may have omitted later attempts. An observed mismatch under the chosen target establishes ever-failed. Every terminal bit and every history containing only observed passes remain unresolved. |

Playwright JUnit can summarize the entire test via `test.ok()`. In a serial group, a sibling can trigger another attempt for a test that already met its expectation. For an expected failure, failed→failed can emit a flakyFailure even though neither attempt mismatched; passed→failed can omit the earlier unexpected pass. Even an expected-pass case can pass and then fail under a sibling-triggered rerun. Neither a clean XML row nor a retry extension identifies both requested bits across these histories. Use Playwright JSON to count actual statuses or mismatches. [Playwright JUnit reporter](https://github.com/microsoft/playwright/blob/v1.65.0/packages/playwright/src/reporters/junit.ts) · [TestCase.outcome](https://playwright.dev/docs/api/class-testcase#test-case-outcome)

Before opting into `junit-terminal`, establish the mapping for the producer version, configuration and population in use. For a finite panel, join complete raw histories by identity and verify the expected pass and final bit on every XML row the profile interprets. A join by itself verifies overlapping known bits only. Missing rich rows and unresolved finals cannot validate a terminal mapping. The CLI rejects explicitly conflicting expectations and outcomes on overlap.

In a full Playwright report, a final binary status establishes terminal when retry ordinals are consecutive in order from zero, even if an earlier status is skipped or unknown. An observed failure proves ever-failed despite a missing ordinal or unrecognized sibling entry. Proving no failure requires every attempt to be resolved. A contiguous prefix is indistinguishable from a complete shorter history in the attempt array. Declare `playwright-partial` when finality is uncertain. A test-level result, configured retry budget, stdout and attachments supply no attempt evidence. Recognized XML profiles leave skipped markers, unknown direct children, status/result attributes and conflicting flaky/failure markers unresolved.

Use the same immutable occurrence identity in both lists and both versions of a report. Duplicates inside an input, a missing case name or a duplicate selection entry stop the command. A selected key absent from its base file remains a separate unknown instance and appears in diagnostics. The same missing key in both lists cancels. Rich-only keys cannot silently enlarge the base population. Per-row rich data joins only on exact keys. Cross-run renames, aliases, repeated cases with identical keys, reporter filters and omitted jobs require upstream reconciliation.

## Interpreting the certificate

Each A-only row has weight +1, each B-only row −1 and every other row zero. Fixed ever outcomes contribute their observed weight. A free row can contribute either zero or its weight. The tool adds minimum and maximum contributions independently across files.

Metadata covers only base rows with a known terminal pass and unknown earlier history. Position lists bind to the exact base bytes in document order. The producer marks positions it could not resolve separately. Skipped or unjoined rows retain their own uncertainty. Within a count cell, the two endpoints come from assigning the known number of recoveries to the smallest or largest weights. Positive presence allows any nonzero count, while zero presence fixes all covered flags to zero. Each endpoint is attainable under this information model. Interior integers may be unattainable. These are deterministic completion bounds for the supplied lists and reporter contracts. Other producer or run constraints can narrow them.

Metadata schema `retry-audit/2` records the target, report ID, formats, row count and SHA-256 hashes of both source files. Regenerate earlier sidecars under the selected contracts. A query checks the base digest, positions and count feasibility. It checks the rich digest against a manifest pin when provided, or against the actual rich bytes on opening. The metadata must come from a trusted producer. With `--open`, the CLI recomputes the metadata to check agreement. Inventory-only XML yields zero eligible terminal passes for this particular compression scheme.

If the requested margin decision is unresolved, the suggestion ranks available rich files by the interval width they might remove per byte. Ties use the report ID. This uses only current uncertainty and file cost. Missing selected keys outside the base do not add to this potential. A rich file may leave ambiguous rows unresolved, or the decision may be possible after less information. The rule has no optimality or minimum-cost guarantee. Each CLI invocation is independent and rereads any earlier files named on its command line.

## Measured behavior

On the study's 20 scored cBioPortal jobs, XML and JSON matched all 7,397 ledger identities. The replay verified an expected pass and an agreeing observed binary final in JSON for all 6,422 XML rows interpreted under `junit-terminal`. The other 975 XML rows were skipped. The rate and recency policies selected 1,860 each. With generic `junit`, the base ever interval was [−342, 342]. The table uses the validated terminal mapping at every stage. Opening every JSON left 989 rows with an unknown ever bit. Every resolved terminal bit and all 6,408 resolved ever bits agreed with the separate archive ledger. Its recorded binary contrast was +3.

| Evidence | Ever A − B before opening extra files | Metadata bytes | Distinct additional rich files to certify A with the suggestion | Raw bytes in those files |
|---|---:|---:|---:|---:|
| Validated terminal XML | [−341, 342] | 0 | 19 | 11,181,252 |
| Presence | [−100, 105] | 4,792 | 6 | 3,559,137 |
| Count | [−10, 20] | 4,716 | 6 | 3,532,977 |
| Positions | [3, 12] | 4,771 | 0 | 0 |
| Open all JSON | [3, 12] | 0 | 20 opened initially | 11,784,195 |

Every query also reads 1,850,322 raw XML bytes plus its lists and control files. Each metadata backfill reads all 11,784,195 rich bytes and the XML base. The distinct-file columns count an opened file once per audit sequence. Repeated CLI invocations can incur additional physical reads. The digest-bound schema, unknown outcomes and raw-byte accounting differ from the original cost study. Timing, network costs and query frequencies are deployment-specific.

From the artifact root, run the offline checks and timing experiment.

```sh
python3 -m unittest discover -s tool -p 'test_*.py'
python3 tool/benchmark.py --rows 10000 --repeat 5
python3 tool/benchmark.py --rows 100000 --repeat 5
```

On arm64 macOS with Python 3.12.16, median end-to-end times for five fresh processes at 10,000 cases were 57 ms for a base query, 87 ms for generating positions, 62 ms for a position query and 92 ms for opening the rich file. At 100,000 cases the same stages took 297, 567, 280 and 683 ms. The synthetic 100,000-row index used 6,214 bytes beside 4,842,992 XML bytes and 14,219,004 JSON bytes. The local run disabled bytecode writes and had uncontrolled OS caching and concurrent workload. The benchmark checks its known contrast on every run. Parsing a file builds an in-memory tree, so memory requirements grow with its size.

The optional real-panel check uses the private scratch directory produced by the nightly replay. It emits aggregate results. After the replay, substitute its printed work directory below. [Nightly acquisition and digests](../DATA-AVAILABILITY.md)

```sh
python3 tool/panel_check.py "$nightly_work/formal/paired-ci" --expect tool/panel-results.json
```

**Which file should be opened next?** On the same single 25% rate-versus-recent query, the hindsight minimum for rich bytes after counts were provided was 2,954,182 bytes. For every order we reveal a file's outcome only once it is opened, update the true certified interval, and exclude zero-width files. Largest current width consumed 2,973,287 bytes, while both width per byte and cheapest first consumed 3,532,977; chronological job ID order used 4,740,875. With presence or terminal evidence the width-per-byte suggestion achieved the measured hindsight minimum. No one ordering dominated across inputs on theoretical grounds. A practical audit can sort by width alone if desired. Run `python3 tool/orders.py` for all four evidence levels, or add `--paired "$nightly_work/formal/paired-ci"` to reconstruct from source. [All cells and comparisons](order-comparison.json)

Playwright's `includeRetries` can retain some retry information for human inspection. Its `onlyFailures` option can omit ordinary passes from the inventory. A selection audit requires all selected occurrence identities or explicit accounting for missing keys. [Playwright reporter at v1.65.0](https://github.com/microsoft/playwright/blob/v1.65.0/packages/playwright/src/reporters/junit.ts)
