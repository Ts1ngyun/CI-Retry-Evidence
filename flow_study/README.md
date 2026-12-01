# When does a recovery-count archive need a network solver?

The crossed CI model gives a diameter for all two-list comparisons subject to fixed scheduling budgets and fixed recovery counts. This extension identifies the bottlenecks that determine the diameter, returns an inspectable certificate, and tests actual CI group identifiers as candidate archive boundaries. Its strongest observed gain over a global count bound is fully explained by disconnected components. The previously constructed nine-row example still requires an internal cut. [Original diameter proof](../methods/proof.tex)

## Exact endpoint criterion

Let reporting cell j supply aⱼ = 2 min(Rⱼ, Pⱼ − Rⱼ), scheduling batch i accept bᵢ = 2 min(kᵢ, nᵢ − kᵢ), and pᵢⱼ count their free rows. Write A = ∑ⱼ aⱼ and B = ∑ᵢ bᵢ. For any set S of cells put a(S) = ∑ⱼ∈S aⱼ and H(S) = ∑ᵢ min(bᵢ, ∑ⱼ∈S pᵢⱼ). The exact width is

$$W=A-\max_S\{a(S)-H(S)\}.$$

*Proof.* For a cut with S on the source side, the arcs into excluded cells contribute A − a(S). For each batch independently, placing it on the source side costs bᵢ, and placing it on the sink side costs ∑ⱼ∈S pᵢⱼ. Taking all cheaper choices and then minimizing over S gives the expression by max-flow/min-cut. Reversing the network gives the same formula starting from B, swapping batches and cells. The empty set permits deficit zero. [Ford and Fulkerson](https://www.cs.yale.edu/homes/lans/readings/routing/ford-max_flow-1956.pdf) · [Gale](https://msp.org/pjm/1957/7-2/pjm-v7-n2-p04-p.pdf)

Suppose A ≤ B. The endpoint bound min(A,B) is exact if and only if every set S satisfies a(S) ≤ H(S). Otherwise its excess over W is the largest Hall deficit. For B < A, use the transposed condition. This is the capacitated supply-demand criterion specialized to these CI capacities. Originality lies in its diagnostic interpretation for this model, and in the reported CI tests. The cut criterion and the residual-graph method are classical. The separate diameter theorem supplies the reduction from two schedules and two recovery assignments. [Original model and witness](../methods/README.md) · [Gale](https://msp.org/pjm/1957/7-2/pjm-v7-n2-p04-p.pdf)

Delete zero-capacity vertices and split the positive-intersection graph into connected components g. Isolated vertices carry zero flow. Summing min(A_g,B_g) bounds W. Equality holds precisely when the smaller-capacity side in every component satisfies its Hall conditions. For a stronger local bound, clip each edge to eᵢⱼ = min(pᵢⱼ,aⱼ,bᵢ), then clip each terminal capacity to the sum of incident eᵢⱼ. Every feasible flow survives these operations. Apply the component bound to the clipped terminal capacities; its exactness has the same componentwise Hall criterion in this clipped network.

A feasible routing whose value equals the clipped component bound proves optimality immediately. The implementation tries a greedy routing in input edge order, then uses shortest residual augmentations when necessary. The optional certificate includes a feasible routing on the original intersections and a matching cut in the original capacities, both checkable by sums. Source-reachable cells give a maximum Hall deficit on the supply side, including when demand is the smaller side. When B < A the analogous *demand* deficit is B − W. A direct certificate needs O(V + E) work and storage, counting all declared vertices and intersection entries. Remaining cases retain the Edmonds–Karp O(V E²) bound on the active network after preprocessing. Python hash-table operations are charged at expected constant time. [Solver](cuts.py) · [Independent checks](check.py)

## Production measurements

The first grid covers **1,301 pipeline-day groups and 11,725,019 candidate executions** in the five released eight-day windows. The budget is one per nonempty batch, or the ceiling of 10%, 25% or 50% of its size. The design name lists the scheduling batch before the double underscore and the reporting cell after it. A footer would hold the number of recoveries among eligible terminal passes in each cell. These are counterfactual summaries of real executions. The repository's original J8 results used different reporting cells. [Full 80-row grid](production.csv) · [Window definitions](production.py)

| Paired budget and reporting design | Window | Strict pipelines / all | Endpoint width | Exact width |
|---|---|---:|---:|---:|
| One per environment, counts by job | GitLab projection | 16 / 21 | 262 | 112 |
| One per environment, counts by job | Playwright first | 7 / 80 | 412 | 396 |
| One per environment, counts by job | Playwright later | 3 / 149 | 408 | 402 |
| One per job, counts by environment | Playwright first | 17 / 80 | 412 | 374 |
| One per job, counts by environment | Playwright later | 17 / 149 | 408 | 370 |
| One per job and environment, counts by environment | Playwright first | 17 / 80 | 412 | 374 |
| One per job and environment, counts by environment | Playwright later | 17 / 149 | 408 | 370 |

All remaining 73 settings gave equality to the endpoint bound. In the GitLab projection example independent pipeline diameters sum to 112, giving total minimax radius 56 versus the endpoint-based bound of 131. Every observed pipeline had equality to the component bound. In particular, this data does not demonstrate a gain over component decomposition. Each of the two Playwright job-based designs uses the same executions and gives the same aggregate outcomes in the table. [All outcomes](production.csv) · [Anonymized flow/cut pairs](cuts.json)

The follow-up uses the two Playwright panels and the upstream `metadata.test_file_path` to separate candidate pools within each pipeline. It covers **28,356 + 54,298 pipeline-file groups**. Four grouping designs carry over and two more use per-test budgets with counts by job or environment. The same four budgets give 48 panel/design/budget cells. In the later panel three related designs at 10% each have one strict group, with total width 404 and endpoint 406. The same three designs also give single strict groups at the one-per-batch budget in both panels. The other 39 settings agree with the endpoint bound. All pipeline-file groups agree with the component bound. Dates, designs and budgets reuse executions, so their counts do not represent independent replicates. Stage two was designed after viewing the pipeline grid. Neither stage measures which summaries organizations currently retain, or how policies influence future outcomes. [All 48 settings](files-production.csv) · [Native-file certificates](files-cuts.json)

Across 20,816 repeated pipeline/problem instances the greedy routing met the clipped bound in 20,814 cases. In the other two, a residual augmentation improved its value. All 1,983,696 repeated pipeline-file problems met the clipped bound on the first routing. Many instances are degenerate or have zero width. The positive-width instance counts are 9,740 and 9,224, respectively. [Pipeline outcomes](production.csv) · [Pipeline-file outcomes](files-production.csv)

Seven-trial alternating-order timings compare value-only calls to two Python implementations. For 128 disconnected easy four-cycles the measured medians were 0.747 ms with the diagnostic and 7.299 ms with the existing solver. For the entire 80-pipeline Playwright panel using per-environment smoke budgets and counts by job, the corresponding medians were 3.297 and 3.633 ms. The 21-pipeline GitLab projection took 2.009 and 2.159 ms. Input preparation and certificate extraction were outside the timer. These single-machine timings describe solver cost on preaggregated inputs. The implementation explicitly includes a rerouting family and an internal-cut family. [All timings](benchmark.csv) · [Benchmark driver](benchmark.py)

## Machine-checked scope

Lean 4.19.0 proves `Crossing.Bridge.integralValues` for every row count, pair of finite partitions, valid or invalid margins, and integer value v. It equates the existence of an original feasible row mask of cardinality v with the existence of a feasible intersection-flow matrix of value v. The proof constructs a mask by taking the required prefix of every intersection and proves exact recovery of the individual flows, both terminal marginals, and their total. Nonfree rows lift to false. Together with the original upper bound, this transfers that upper bound to the conventional integral network. [Bridge](FlowBridge.lean) · [Original formal model](../methods/CrossingModel.lean)

A second result, `BatchAttainment.balancedDiameter`, constructs top and bottom allocations for any batch with positive, zero and negative weights whose two sign populations differ by at most one. The difference is min(number of signed rows, 2 min(k,n−k)). It proves that every other pair of feasible allocations has a weakly smaller difference. This is the count-level batch step of the attainment proof. Both new theorems compile with only `propext`, `Classical.choice` and `Quot.sound` in their transitive axiom closures. A full Lean proof of `CrossedDiameter` remains open. Its outstanding steps include simultaneously padding cell selections, equitably coloring the resulting row multigraph, constructing the two recovery masks and two schedules, and assembling the row-level objective. Real-valued flow integrality and the minimax midpoint are separate paper results. [Batch attainment](BatchAttainment.lean) · [Paper construction](../methods/proof.tex) · [Equitable coloring](https://www.numdam.org/article/M2AN_1971__5_3_3_0.pdf)

## Reproduce

Run these commands from the artifact root. Use Python 3.12 for the empirical analysis and the two packages in `formal/requirements.txt`. The row-level enumerator, flow checker and synthetic-only benchmark use the standard library. Running the checker evaluates 4,342 exhaustive row instances, 2,500 seeded random instances, two regressions, and 16 archived real flow/cut pairs. The random cohort contains 108 suboptimal greedy flows and five strict local bounds. [Checker](check.py)

```sh
python3.12 flow_study/check.py
python3.12 flow_study/benchmark.py --output /tmp/ci-synthetic-benchmark.csv
build_dir=$(mktemp -d)
lean -o "$build_dir/CrossingModel.olean" methods/CrossingModel.lean
LEAN_PATH="$build_dir" lean flow_study/FlowBridge.lean
lean flow_study/BatchAttainment.lean
```

Generate a fresh statistics replay using the release's raw-data instructions. Set `data_dir` to `formal/data-study` under the resulting private replay directory. The driver uses the original ledger and replication/ledger subdirectories and reads the original Playwright shards for the native-file analysis. The code checks that every ledger candidate maps to one upstream file. Compare the two CSV grids and anonymized certificates byte for byte. The benchmark is machine-dependent. [Data acquisition and pinned dependencies](../DATA-AVAILABILITY.md)

```sh
out_dir=$(mktemp -d)
python3.12 flow_study/production.py "$data_dir" --output "$out_dir"
python3.12 flow_study/production.py "$data_dir" --files --output "$out_dir"
for name in production.csv files-production.csv cuts.json files-cuts.json; do
  cmp "flow_study/$name" "$out_dir/$name" || exit 1
done
python3.12 flow_study/benchmark.py --data "$data_dir" --output "$out_dir/benchmark.csv"
```
