# Replaying the original reports and Parquet shards

Each invocation creates a new private child directory under `--work` and prints its path. A run with no cache fetches its inputs from the listed upstream sources. A successful run prints the route name followed by `verified.` after checking the regenerated results. Partial downloads and intermediate results stay in the child directory. Keep the entire scratch tree private because the original files can contain names, test output and build metadata.

Use Python 3.12 on macOS or Linux. The Parquet routes use the two pinned packages in `formal/requirements.txt`. Online acquisition uses curl. The consumer route additionally uses Node.js. Online Camel archive acquisition requires the GitHub CLI with read access to public Actions artifacts for apache/camel. Run the following from the study directory.

```sh
scratch=$(mktemp -d)
python3.12 -m venv "$scratch/env"
"$scratch/env/bin/python" -m pip install -r formal/requirements.txt
"$scratch/env/bin/python" scripts/replay_sources.py statistics --work "$scratch/runs"
"$scratch/env/bin/python" scripts/replay_sources.py nightly --work "$scratch/runs"
"$scratch/env/bin/python" scripts/replay_sources.py consumer --work "$scratch/runs"
"$scratch/env/bin/python" scripts/replay_sources.py camel --work "$scratch/runs"
```

| Route | Acquisition and verification |
|---|---|
| `tum` | Downloads 20 original Teamscale and Playwright shards in each of two date panels. Verifies each author SHA-512 before computing the two original and two replication project windows. [TUM dataset and DOI](https://doi.org/10.14459/2025mp1836976) |
| `gitlab` | Requests byte ranges from the TUM WebDAV files. The 219 records in `sources/ranges.json` pin offsets, ETags and SHA-256. They cover all 109 file footers and ten selected first row groups. Regenerates the projection bytes, checks their SHA-512, excludes other row groups using their metadata and reconstructs the GitLab policy and coverage tables. Each full upstream file's author SHA-512 is recorded separately. The ranged run authenticates the downloaded portions against their frozen range hashes. |
| `temporal` | Uses the two-project date manifest to select the three reported temporal windows, verifies the original Parquet bytes by SHA-512 and recomputes the daily and window-level results. |
| `statistics` | Rebuilds `tum`, `gitlab` and `temporal` in the same new directory. Replays all five policy ledgers, date-level sensitivities, opportunity counts, margins and the three minimax tables. The archived clock comparison is used to check independently calculated values. |
| `nightly` | Reads the frozen inventory and the 44 CircleCI report URLs and SHA-256 values in `sources/nightly.json`. Regenerates matched JSON/XML reports, scoring comparisons, file-necessity certificates and cost tables. |
| `consumer` | Retrieves the 26 reports in `sources/consumer.json`, the published cBioPortal report and its commit-pinned decision code. Recomputes six native, four terminal and six marker decisions, and checks 78 history entries against the published table. The original generative prose is outside this comparison. [Consumer auxiliary inputs](sources/consumer/auxiliary.json) |
| `camel` | Reads 59 GitHub Actions archives for 19 recorded runs by numeric artifact ID and SHA-256. Compares log recoveries with JSON, extracts the recorded collector's formatting functions, and checks rendered output against archived comment artifacts and historical body hashes. Live comments can change. [Archive frame](sources/camel.json) · [Collector revision](sources/camel/collector.json) |

To reuse a prior run, pass its printed child directory as `--cache`. The runner copies only original inputs listed for that route and verifies them. Its code, inventories, checksums and expectations come from this release. `--offline` requires the full input frame in the cache. Without that flag a missing or mismatching cached input triggers acquisition from upstream. For example, with `prior` set to the path printed by a completed statistics run:

```sh
"$scratch/env/bin/python" scripts/replay_sources.py statistics --offline --cache "$prior" --work "$scratch/runs"
python3 scripts/check_replay_isolation.py
```

CircleCI and GitHub control artifact retention and access. An expired file with no matching private copy prevents a complete raw replay of that route. The aggregate verifier continues to operate from the released tables. The inventories describe the original selection and keep the project-specific upstream identifiers needed to request the data. The redistributable release contains aggregate evidence, manifests and analysis code. [Aggregate verification](REPRODUCIBILITY.md)

The TUM deposit metadata retrieved for this audit contained no rightsList entry. We provide the upstream reference, selected public file locators and digests, our analysis scripts, and our own computed aggregates. No redistribution licence for the original TUM shards, CircleCI reports, Maven logs, GitHub comments or their embedded contents is asserted. Permission for controlled sharing of the historical private archive has not been established. Examples in the study archive use authored synthetic reports and fictional titles. Raw production reports and production test-level titles remain excluded. Each reader obtains upstream material under the terms applicable to their own access. [DataCite deposit record](https://api.datacite.org/dois/10.14459/2025mp1836976)

### Chromium and WebKit windows

The two [source manifests](external_validation/README.md) list 60 production report members, build IDs, revisions, acquisition clocks and SHA-256. Chromium zip members come from the public builder store. WebKit reports come directly from its results service; the service can retire records. The public additions contain our analysis and aggregate count tables. The raw reports and row-level projection remain private. A legitimately obtained local projection supports later reanalysis even if an upstream URL expires. The release includes no grant to redistribute the upstream archives. Monte Carlo and codec tests use generated data, distinguished from the producer observations.
