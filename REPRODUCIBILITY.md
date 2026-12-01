# Reproduction and verification

Python 3.11+ suffices for the default independent aggregate checks. Run these commands from the published study directory or the extracted study attachment.

```sh
python3 scripts/verify.py
```

The program hashes the release, runs the fixed-input regression and exhaustive small-instance checks, reconstructs paired block percentiles using multinomial multiplicities, and checks the original margin, failure definitions, per-file necessity and sufficient-cost certificates. It uses the published aggregate rows. It cannot independently identify the robots, comments or test cases hidden by a source archive once that archive expires.

The optional upstream replay is described in DATA-AVAILABILITY.md. It runs in a local scratch copy. Downloaded data may contain personal and third-party material and should remain outside version control. Reanalysis of raw data uses Python 3.12, DuckDB 1.4.3 and PyArrow 26.0.1. Production replay can additionally require curl, Node, a GitHub CLI session with read access and live upstream access.

The Lean part uses Lean 4.19.0 (6caaee842e94). With that version on PATH, run `lean methods/CrossingModel.lean`. The printed axiom closure for the row-indexed upper bound and maximum existence is contained in the standard axioms propext, Classical.choice and Quot.sound. There is no machine-checked converse. [Proof and assumptions](methods/README.md)

The statistics route stages the mathematical code, regenerates the fixed-list, nested and crossed tables, and compares all three to the release. To rerun just those calculations, run these commands from the printed statistics work directory.

```sh
python3 formal/method/minimax/minimax.py --require teamscale --require playwright --require teamscale_later --require playwright_later --require gitlab_projection
python3 formal/method/minimax/crossed_study.py --require teamscale --require playwright --require teamscale_later --require playwright_later --require gitlab_projection
```

The packaged tables cover 40 scored days in five windows, plus one total per window. The default checker verifies that all observed contrasts fall in the published fixed-list intervals and that zero jobs improved the elementary bound. The 1,200 extra small cases use a separate schedule-pair enumerator.
