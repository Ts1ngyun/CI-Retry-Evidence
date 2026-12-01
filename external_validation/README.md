# External production reports from Chromium and WebKit

Two new production archives contributed 40 complete builder reports. The registered expected-PASS comparison found no strict change of winner across 36 scored builds. It recorded one tie becoming a win. A separate analysis of WebKit demonstrates that counting recoveries can certify a selection when the target includes tolerated non-passes. These two outcomes answer different questions.

## Frame, chronology and gate

| Builder | Build numbers | First to last archive availability (UTC) | Frame |
|---|---|---|---|
| Chromium Linux Tests, blink_web_tests | 100000–100019 | 2021-05-04 11:08 to 2021-05-05 02:10 | Round-number historical block. A numeric slot is retained even if unavailable. |
| WebKit GTK-Linux-64-bit-Release-Tests | 28763–28782 | 2026-11-30 11:13 to 2026-12-01 15:56 | Twenty slots ending at the largest build number in the discovery directory. |

The builder and date choices were made for accessibility. Before opening these outcome reports, a local protocol fixed the build ranges, primary 25% budget, policies, controls and margin. Its SHA-256 is `82aefc3629a8b475dfdc0eb10fb818337427baedc2667f6fa1813a65448f1d66`. There was no independent registration. A format probe on one report per project informed the identity join and timestamp checks. Both engines run web-platform tests with shared lineage. The frame covers short, noncontemporaneous blocks without project-level random sampling. The predecessor's Chromium exclusion involved an unrelated collector with missing job identities. The new direct Chromium archive identifies its builder and numbered job.

The first two usable builds per producer provide warm-up. A candidate is a test path reported as offered on the given builder/build, with an explicit or producer-supported inferred expectation of exactly PASS. At a ceiling budget of 25%, the primary contrast is the cumulative smoothed rate of past terminal non-passes minus the most recent past terminal indicator, both ranked descending. Unseen tests receive 0.5 in both policies. Ties and the hash-only control use identical SHA-256 order within a build. The 10% and 50% budgets and two hash comparisons provide the registered controls. Inputs include only lower-numbered builds whose availability proxy precedes the decision cutoff. The current build's observed inventory defines the offered tests. This is a retrospective scheduling replay, without a recorded prelaunch roster.

Chromium's schema describes test start time, but the producer in these revisions fills the field during summarization. The replay uses the committer timestamp embedded in the immutable source commit from each archive's LAST_CHANGE, with each earlier GCS archive's Last-Modified as its availability proxy. This assumes the source timestamp precedes test execution and the archive clock is comparable. One to eighteen historical reports were available on scored Chromium builds under that conservative gate. WebKit uses Buildbot's start and the later of the previous build's completion and its two source modification times. Its scored builds used two to nineteen prior reports. The archive contained every integer slot in both windows. The metadata records hashes and links for the actual command headers, source checkouts and input files. Refer to the dated [Chromium output specification](https://chromium.googlesource.com/chromium/src/+/dd10cfc4d508718a34de88c76b92b258d34ff80e/docs/testing/json_test_results_format.md), [Blink producer](https://chromium.googlesource.com/chromium/src/+/dd10cfc4d508718a34de88c76b92b258d34ff80e/third_party/blink/tools/blinkpy/web_tests/models/test_run_results.py) and [WebKit report index](https://build.webkit.org/results/GTK-Linux-64-bit-Release-Tests/).

## Label and inventory checks

Chromium stores ordered result tokens. Within the primary expectation stratum, an earlier concrete non-PASS followed by terminal PASS is a recovery. WebKit records a distinct retry outcome and suppresses ordinary PASS/PASS rows. We join its companion stats trie, which the producer derives from all non-skipped initial results, remove separately emitted other-process crashes and recover suppressed initial passes by identity. All explicit rows join to measured paths. The explicit initial pass count plus inferred passes equals the producer's reported total on each of 20 builds. Omitting the join would discard 1,907,213 expected passes over the full 20-build WebKit frame. Buildbot command headers for every build contained no repeat or iteration flags. The checked runner defaults each count to one. Initial crashes are never retried on GTK, missing results are excluded from retries, and the other eligible cases receive at most one retry. All usable WebKit records passed checks on distinct tokens and retries. Generic repetitions could invalidate this decoder for other commands. The producer source hashes agree across each project's first and last selected revisions. See the [WebKit result producer](https://github.com/WebKit/WebKit/blob/5c4f97b103f6456b01c527167eb9b0b6dd08906d/Tools/Scripts/webkitpy/layout_tests/models/test_run_results.py) and [companion stats producer](https://github.com/WebKit/WebKit/blob/5c4f97b103f6456b01c527167eb9b0b6dd08906d/Tools/Scripts/webkitpy/layout_tests/controllers/manager.py).

## Results

| Outcome target, scored builds | Offered | Terminal non-passes | Recovered | Unresolved | Aggregate terminal / ever contrast, rate minus last | Builds with exact count certifying a strict winner |
|---|---:|---:|---:|---:|---:|---:|
| Expected PASS, Chromium (18) | 2,040,330 | 0 | 1,487 | 0 | 0 / 0 | 0 |
| Expected PASS, WebKit (18) | 1,716,781 | 51 | 176 | 0 | +4 / +5 | 0 |
| All eligible expectations, Chromium (18), post hoc | 2,115,874 | 56,702 | 1,497 | 198 | +403 / +402 | 0 |
| All eligible expectations, WebKit (18), post hoc | 1,834,145 | 99,678 | 179 | 0 | +692 / +693 | 18 |

At the primary budget, none of the 36 builds gave a strict reversal. Each build had fewer than twice its rounded-up one-per-thousand margin in recovered observations. Even separating all recoveries into one policy's exclusive selection could not move a comparison across that margin on both sides. In Chromium, no terminal failure was observed in the primary eligibility stratum and the two policies differed on only 8.94 tests per side per build on average. In WebKit they differed on 28.39 tests per side. Only WebKit build 28766 moved from a tie to +1. No strict reversal occurred in the 324 registered build/budget/policy comparisons, which reuse the same outcomes.

Mask the locations of the recoveries and retain the observed terminal outcomes. On the primary WebKit comparison, adding the per-build recovery count reduces mean interval width from 56.56 to 14.89 captures, with neither input certifying a strict winner. On Chromium both widths average 17.89. In the post hoc WebKit sensitivity, adding the count raises strict winner certification from zero to eighteen of eighteen builds; every resulting lower endpoint is at least +3. In the corresponding Chromium comparison no strict winner is certified. This is a property of the replayed policies, observed contrast and recovery counts in each window. The broader target counts concrete runner non-passes even when expectations permit them. It therefore includes tolerated failures. The 198 broader Chromium unknowns occupy no primary symmetric differences. Other broader queries report unknown weights separately and their stored intervals describe only their resolved contributions.

## Reproduction

Run from this directory with Python 3.9 or newer. The public aggregate check uses only the standard library.

```sh
python3 verify.py
python3 fetch.py /path/to/private-cache
python3 analyze.py /path/to/private-cache --verify
python3 analyze.py /path/to/private-cache --all-expectations --verify
python3 portable.py /path/to/private-panel.bin.xz --build-from-cache /path/to/private-cache
```

The final command constructs a local normalized per-test panel, then independently recomputes every contrast and fixed-count endpoint from anonymous integer path IDs, stored tie order and eligibility/outcome codes. A subsequent call with only its panel path reruns this independent checker offline. Rich inputs comprise 768,469,020 bytes across 60 files. The acquisition script reads only required byte ranges of generation-pinned Chromium zip archives and directly retrieves WebKit's two distinct JSON files. An existing cache is always hash-checked. The public package contains only aggregate analysis and source receipts. We verified access on 2026-12-01 UTC. WebKit's live directory offers no permanence guarantee known to this study. A first-hand expiry date has not been established.

In `comparisons.csv`, a positive value favors the left policy. `swap` is the size of each selected-only side. The three `*_pass` counts give allowed sites for a masked recovery on the positive, negative and zero-weight rows. With H recoveries, assign H sites in increasing contrast weight to attain the low endpoint and in decreasing weight to attain the high endpoint. Without H, every terminal pass can independently conceal a recovery. The same columns appear in the broader sensitivity. `summary.json` is verified against both pairs of files. `sources.json` provides per-build source, identity and clock receipts. `producer_sources.json` pins the format checks.

The 18 scored builds per project contain 113,391 distinct Chromium paths and 95,431 distinct WebKit paths in the primary expected-PASS frame. The broad frame contains 117,587 and 101,946 respectively. Count within producer using `python3 units.py /path/to/private-panel.bin.xz`. The same paths recur across builds. These are path identities, not independent software projects or distinct defects. [Scored identities](units.json)
