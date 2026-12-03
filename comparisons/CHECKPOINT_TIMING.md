# Paired timing protocol for checkpoint stability

**Question.** Does replacing repeated sorts of the top ten IDs with an admission counter change end-to-end query latency on the existing SIFT1M holdout? The outcome of primary interest is the 95th percentile for each adaptive setting.

- Compile the [sorting implementation](https://github.com/limingrui679-design/adaptive-graph-search/commit/89586d6d365cb9c3851646dda09bb6a41c631ae2) and the [counter implementation](https://github.com/limingrui679-design/adaptive-graph-search/commit/68e35ea6bd1886b3632d001aa49599c99121d77a) with the same C++ compiler and flags. Both query the same prepared million-vector graph through the existing single-query timer. Its interval includes the native call and the return of ten IDs.
- Run both published adaptive settings (expansion budget 192, gaps 0 and 0.16). Include native fixed HNSW at width 64 as a control: its search path does not use the checkpoint. Choose all three settings before collecting timing observations.
- Run eight paired rounds per setting. In each pair, both implementations receive the same permutation of all 8,000 held-out queries, after 256 warm-up queries drawn from the disjoint validation split. Finish the whole block for one implementation before timing the other. Balance which implementation runs first (four rounds each), independently balance handle allocation order, and rotate the order of the three settings.
- Check each block's ordered neighbours, distance calls and expansions against the committed query-level reference. Retain both per-query times in nanoseconds, an output fingerprint per block, build versions, machine details and input hashes.
- Compare the two block p95 values within each round. Report the median percentage change, all eight paired changes, and the medians for each measurement order. The percentile uses linear interpolation. Also report p50 and the fixed-HNSW control. A percentage below zero means lower latency with the counter build.
- Interpret variation across these repeated passes as timing variation on one machine. The 8,000 distinct queries are reused across rounds. New hardware produces new latency observations. CI checks the published output fingerprints and reconstructs the summary from the original measurements.

## Interleaved follow-up

The eight full-pass pairs yielded opposite median directions across the two adaptive settings, and the fixed-search control differed by 21.0% at p95. To reduce the time between matching measurements, repeat the same three settings, eight rounds, compiler, query permutations, corpus and reference-output checks on the same machine. Start each round by warming both handles with the same 256 validation queries. Split its held-out sequence into 100 consecutive groups of 80. Both builds process each group before the next begins. Alternate which build is first at every group and keep the original round's opening order. Each build now goes first for exactly 4,000 queries per setting and round.

Keep the original full-pass measurements. Use the same paired round-level p95 summary for the follow-up. Also compute p95 separately on the matched queries in each measurement order within each round. Report the median of those order-specific paired changes. Publish all rounds and the unchanged fixed-search control under both schedules.

## Reproduce the comparison

Use a clone containing both pinned revisions. The [benchmark setup](../README.md#run-it) prepares `data/base.u8`, `data/queries.u8`, the validation and test ID files, and the sealed `data/graph.bin`. The measurement command builds both shared libraries in temporary directories. Choose a fresh output directory for each machine or session.

```sh
python -m comparisons.measure_checkpoints data runs/checkpoint-timing-local
python -m comparisons.timing_report runs/checkpoint-timing-local
```

To check the published measurements with Python 3.11 or newer, run `python -m comparisons.timing_report` from the repository root. This reads the paired timing archive, verifies the query order and both implementations’ output fingerprints against the historical neighbours and work counters, and rebuilds both summary tables. [Per-round results](checkpoint-timing/rounds.csv) · [Paired query times](checkpoint-timing/queries.csv.gz) · [Hardware, source revisions and hashes](checkpoint-timing/run.json)
