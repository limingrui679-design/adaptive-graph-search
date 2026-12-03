# Reference comparison

The benchmark measures Facebook Research’s Faiss HNSWFlat alongside the native C++ graph on the same one million SIFT vectors and 8,000 held-out queries. Radius recall includes distance ties. ID recall is also present in the original results.

[Measured comparison](results.csv) · [Implementation](benchmark.py)

[Checkpoint latency experiment](CHECKPOINT_TIMING.md) compares the two native implementations on matched queries, with the fixed-width search as a control.

### Continue the same search

Compare each adaptive stop to the same fixed-expansion path continued to its published budget of 192. Both released gap settings use the same index, holdout and top-ten radius. Record changes in neighbour IDs separately from gains in radius recall. Stopping depth is an observed outcome of each query. The replay gives a retrospective cost and benefit of additional search.

```sh
make all
python -m comparisons.continue_search data /tmp/full-budget.csv.gz
python -m comparisons.stopping_cost --reference /tmp/full-budget.csv.gz
```

The first command-line module checks the fixed prefixes against all 16,000 archived adaptive results, then rescans the returned descriptors to score the 8,000 full-budget results. Use a fresh output path. Compare its decompressed CSV with [the published rows](fixed-192-continuation.csv.gz). The second module reconstructs [the aggregate table](stopping-cost.csv) from per-query records. Omit `--reference` to check the published archive.

## Result

At 98% target recall, under a 400 µs validation p95 ceiling, the adaptive setting qualified and returned 98.14% recall at 341.1 µs. Native fixed-width search reached 98.17% at 177.8 µs. The adaptive rule examined fewer distances, while fixed-width had the better tail latency. Faiss at width 128 returned 98.41% at 542.7 µs on this hardware.

The new selection table chooses settings on validation only. A 250 µs ceiling and an 800 µs ceiling can lead to different feasible families. Empty cells explicitly record infeasibility or an unmeasured independent setting.

## Reproduce

The Faiss measurements used version 1.13.2. The reproduction command below reads the sealed timings. Full index construction and timed runs are documented in the repository protocol.

From the repository root, run `python -m comparisons.check`. The command recomputes every row of the public comparison.

[Upstream project](https://github.com/facebookresearch/faiss) · [Upstream source snapshot inspected](https://github.com/facebookresearch/faiss/tree/ee640eefc8a46e241d0d374c23ff5e4d90ce6ce7)
