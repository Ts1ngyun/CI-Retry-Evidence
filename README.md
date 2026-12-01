# CI Retry Evidence

CI Retry Evidence studies how missing retry outcomes limit comparisons between equal-budget test selections. The package contains a model-specific characterization of the comparison bound for crossing groups, its implementation, a constructive proof, independent finite checks, policy replays and aggregate evidence from production CI archives. The study has undergone internal AI review. It has not received external human peer review or appeared in a scientific journal.

## Reversal opportunities, archive choices and a working CLI

[Current study, proofs and comparisons](STUDY-UPDATE.md) · [Run the CLI](tool/README.md) · [Two additional production builders](external_validation/README.md)

Run `python3 scripts/verify_extensions.py` for the new offline checks with Python 3.11 or newer.

## Original frozen results

- The three-project panel contains 20,265,298 offered instances over 95 project-days. The original short-history replay had eight strict changes of direction between terminal and ever fail-like outcomes. At the prespecified margin, one capture per thousand offered on **both** sides, the actual eligible label counts and budgets ruled out such a reversal on all 95 days. On Playwright, expected-status and native runner outcomes even gave different whole-window winners.
- A single exact recovery-count partition admits sharp limits on how much an archived comparison can vary. The crossed-group theorem constructs two feasible selections and two completions that attain the maximum flow value. On the five measured windows a simple bound gave the same value.
- In 20 cBioPortal nightly jobs, knowing which jobs had zero recoveries accounted for the measured 59.4%–68.2% reduction in subsequent rich-file bytes. Exact counts narrowed the score bounds further and did not reduce file reads beyond a presence indicator. A keyed 274-byte raw index of recovered XML positions resolved all nine queries without opening any rich file. Backfilling required scanning 11,784,195 raw rich-report bytes plus the XML base. On the primary query the total gzip reads including the common base and policy table were 839,926 bytes for direct structural auditing, 226,712 using producer-supplied indices, and 1,092,187 for an offline index backfill followed by a cold query.

## Verify or cite

Run `python3 scripts/verify.py` from this module with Python 3.11 or newer. It checks the signed-contrast arithmetic, archive sufficiency statistics, recovery-cost certificates, block percentiles and constructive examples. The separate raw replay has pinned upstream inputs and additional dependencies.

[Reproducibility](REPRODUCIBILITY.md) · [Data availability](DATA-AVAILABILITY.md) · [Methods and proof](methods/README.md) · [Limitations](LIMITATIONS.md) · [Audit and revisions](AUDIT.md) · [AI and human contributions](AI-CONTRIBUTIONS.md) · [中文说明](README.zh-CN.md) · [Citation metadata](CITATION.cff)
