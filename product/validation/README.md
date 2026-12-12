# When should search do more work?

The graph policy chose extra exploration for 855 of 4,000 test queries at a 98.75% recall target. Only 157 of those 855 gained a neighbor inside the true top-ten distance. The policy saved 19.65% of distance evaluations against always running to 192 expansions. Its test recall fell short by 0.22 percentage points.

| Target | Calibration recall | Test recall | Mean distance calls | Splits meeting target after calibration |
| ---: | ---: | ---: | ---: | ---: |
| 98.00% | 98.345% | 98.0300% | 1,808.32 | 21 of 21 |
| 98.50% | 98.515% | 98.2525% | 1,978.82 | 17 of 21 |
| 98.75% | 98.830% | 98.5300% | 2,154.74 | 16 of 21 |
| 99.00% | 99.000% | 98.7450% | 2,389.86 | 1 of 7 |

The first three result columns describe the primary partition. The last column counts successes among partitions that met the target on calibration. Only seven of 21 partitions qualified at 99%. Even full continuation reached just 98.8925% on the primary test partition.

### Graph policy

Repartition the 8,000 archived SIFT1M evaluation queries by ordering the SHA-256 digests of `route-v1/SIFT/<query_id>`. Use 2,000 to fit a rule, 2,000 to choose a cutoff, and 4,000 for evaluation. The archived adaptive search uses a gap of 0.16. For each early stop at 24, 48 or 96 expansions, split the distance calls already made into training thirds at that depth. In each of nine cells, calculate additional radius hits per additional distance evaluation from continuing to 192. Rank cells on that training ratio. The decision for a new query uses only its depth and work so far.

Choose the smallest prefix of ranked cells achieving each calibration target. If none qualifies, flag infeasibility and continue every eligible query. A radius hit is one returned point within the exact tenth-nearest distance. Tied IDs may differ. The script verifies aligned query sets, unique result IDs, nondecreasing calls and hits, and equality at the final depth.

At 98.75%, continuing a uniformly random fraction of eligible queries at the same expected test work would yield 98.3721% recall. This descriptive reference linearly interpolates between stopping and continuing everyone using the observed work fraction. The interpolation estimates recall only. It cannot estimate run time. Fixed-width ef=128 reached 98.03% with 1,941.26 mean calls.

Repeat with 20 additional salts `SIFT-1` through `SIFT-20`. The primary partition was the lowest of the 21 test recalls at 98.75%. The median was 98.8325%. These partitions reuse queries and share a graph. They measure sensitivity within a previously published benchmark, without independent external replication.

### Paper search

A separate test uses 300 SciFact queries. Hash-order them with the salt `SciFact` and fit on the first 150. Compare constant rankers against all one-cutoff rules on distinct query term count with at least 15 fitting queries on each side. Check exact-rank agreement against the archived oracle flags for all 1,500 top-ten lists.

Among 265 candidates, choosing dense accumulation every time minimized fitting cost. Dense was fastest on 147 of 150 test queries. Averaging archived per-query medians from 12 warm runs gave 30.5197 µs for dense. Even choosing the fastest method after seeing each test timing averaged 30.4303 µs. Results depend on the original host and exclude routing overhead.

### Reproduce

Use Python 3.9+ with the standard library. From this directory, supply both [exact retrieval](https://github.com/limingrui679-design/exact-ranked-retrieval/tree/fc5858e14d7b4d34e7a9e246eb8eb3b64f0a1dd9) and [graph search](https://github.com/limingrui679-design/adaptive-graph-search/tree/238a298b39ea8aea33d5d75d24f08afebbd79467) checkouts. The script verifies the six input hashes. Omit `--check` to regenerate [results.json](results.json).

```sh
python3 analysis.py --exact /path/to/exact-ranked-retrieval --graph /path/to/adaptive-graph-search --check
```

The source experiments use [SciFact](https://github.com/allenai/scifact) by Wadden and colleagues, [BEIR](https://github.com/beir-cellar/beir) and [ANN-Benchmarks SIFT1M](https://github.com/erikbern/ann-benchmarks#data-sets). The new comparisons use the projects’ recorded native runs.

### Inspect the published figures

[Open the interactive study](https://ranked-retrieval.limingrui2.chatgpt.site/?study=recall). The target control changes the decision threshold on a fixed comparison. The values in the table and downloaded chart use the same rows. From this directory, run `python3 figures.py --check` to compare computed results with the published panels. Run `node cover.mjs preview.png` with Chrome installed after installing the product’s pinned Playwright dependency to render the social preview. The readout uses the same numeric data as the study. The main experiment retains its own settings when the study closes.
