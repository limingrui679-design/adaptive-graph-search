# Does the advantage survive a million-vector index?

[Interactive comparison](https://limingrui679-design.github.io/adaptive-graph-search/batches.html#scale) · [Design](PLAN.md#follow-up-on-a-different-scale) · [Raw reconstruction](scale.py) · [Machine-readable results](results/sift.json)

The gap rule led all nine smaller comparisons. We froze it and moved to the original SIFT1M graph, with 62.5 times as many vectors and a different descriptor. The answer depends on what a service promises its users.

## Two ways to judge the same 8,000 searches

At **224 base calls per query**, the gap rule recovered 51,639 of 80,000 result slots inside the true tenth-neighbour radius. Equal allocation recovered 50,429. That adds **1,210 hits** at the same total cost of 2,650,645 distance calculations per policy. The mean improved by 1.5125 percentage points (paired 95% interval 1.278 to 1.741).

For a service that needs at least nine hits, **376 searches crossed upward and 374 fell below the threshold**. The net improvement was two passing queries out of 8,000. In all, 1,614 queries gained hits, 1,341 lost hits and 209 lost at least three. An average gain alone gives little reason to switch if the nine-hit threshold is the objective.

[Change the required number of hits](https://ranked-retrieval.limingrui2.chatgpt.site/?view=graph&budget=224&goal=9#graph). At the same 224-call budget, requiring at least eight hits gives a net gain of 142 passing queries. Requiring ten gives a net loss of 187. The [paired transition table and batch intervals](../../product/decisions/README.md) account for queries moving in both directions.

| Mean base calls | Equal hits | Gap hits | Digit tables, seeds 7 / 37 / 101 | Hindsight limit | Newly pass / newly miss | Net passes |
|---:|---:|---:|---:|---:|---:|---:|
| 160 | 41,612 | 42,537 | 42,410 / 42,592 / 42,511 | 50,216 | 373 / 261 | +112 |
| 224 | 50,429 | 51,639 | 51,513 / 51,630 / 50,682 | 57,862 | 376 / 374 | +2 |
| 288 | 56,436 | 57,729 | 56,892 / 56,966 / 56,809 | 58,730 | 261 / 147 | +114 |

At 160, the table fitted on source seed 37 beat gap by 55 hits, even though the other two tables scored lower. Selecting the winning table after seeing this test would favour it unfairly. We keep all three. At this budget, 1,689 searches lost hits and only 1,590 gained, despite the positive aggregate difference. At 288, the corresponding counts were 434 losses and 1,431 gains.

## What was held fixed

* The [ANN-Benchmarks SIFT1M file](https://ann-benchmarks.com/sift-128-euclidean.hdf5) contains one million 128-dimensional base vectors and 10,000 queries. We used the repository's original 8,000 holdout IDs in order. The other 2,000 are excluded from scoring. The C++ driver skips a 1,024-row header group drawn from the validation IDs. All priority tables were learned from MNIST.
* The target has one graph, with degree 16, construction width 80 and seed 731. We grouped all 8,000 queries into 250 batches of 32. Each batch spends exactly its prescribed base budget plus the same entry, upper-layer and exact-tail work. Distance counts alone cannot establish a latency benefit.
* The gap-versus-equal intervals resample 250 paired batches with replacement for 4,096 replicates. The three source tables share this one target. They do not triple the sample size. The original SIFT performance was already known when we chose this follow-up.
* The Python search independently follows the graph's link arrays, computes squared distances directly from source bytes and checks the true cutoffs against the publisher's tenth IDs and distances. The C++ search receives no test labels. For all 120,000 policy–budget–query decisions, work and ordered neighbour IDs must match Python exactly.

## Reproduce

Install the root benchmark dependencies. From the repository root, run the archive-only check with Python 3.11 or newer.

~~~sh
python -m comparisons.batch.scale
~~~

For the source check, use the same descriptors and graph as the main benchmark.

~~~sh
make all test
python tools/prepare.py data
build/ann build data/base.u8 data/graph.bin 16 80 731
python -m comparisons.batch.scale --cache data
~~~

For a separately downloaded HDF5 file, pass its path with `--source` to both Python commands. The [hardware workflow](../../.github/workflows/hardware.yml) runs the reconstruction after timing the original policies. The compressed rows follow the 8,000 fixed query IDs, each with eight checkpoints from 96 to 320 base calls. The archive-only path recalculates the allocation, dynamic-programming upper bound, paired outcomes, intervals and display data from those rows.
