# Paired timing protocol for checkpoint stability

**Question.** Does replacing repeated sorts of the top ten IDs with an admission counter change end-to-end query latency on the existing SIFT1M holdout? The outcome of primary interest is the 95th percentile for each adaptive setting.

## Results

On an Apple M4, the sign of the adaptive p95 change reversed for both gap settings when the builds switched from full passes to groups of 80 queries. The fixed-width control, which bypasses this checkpoint, went from a 21.01% difference to 1.06%. The counter preserves the ten neighbours and the amount of search work on these queries. The timing evidence leaves the size and direction of an end-to-end speedup unresolved.

| Search setting | Full-pass p95 change | Rounds faster | 80-query p95 change | Rounds faster |
| --- | ---: | ---: | ---: | ---: |
| Adaptive, gap 0 | −5.37% | 5 / 8 | +0.51% | 3 / 8 |
| Adaptive, gap 0.16 | +7.45% | 3 / 8 | −1.50% | 6 / 8 |
| Fixed-width HNSW, width 64 (control) | +21.01% | 3 / 8 | +1.06% | 3 / 8 |

Each percentage is the median of eight paired changes in p95 query time, measured relative to the sorting build. Negative values mean the counter build was faster. Both schedules reuse the same 8,000 distinct held-out queries. Together, the two builds, three settings and two schedules produced 768,000 timed queries, excluding warm-ups. Downloads include p50, all eight paired changes and each measurement order. [Full-pass summary](checkpoint-timing/summary.csv) · [80-query summary](checkpoint-timing-80/summary.csv)

## Original full-pass protocol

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

Use a clone containing both pinned revisions. The [benchmark setup](../PROJECT_GUIDE.md#run-it) prepares `data/base.u8`, `data/queries.u8`, the validation and test ID files, and the sealed `data/graph.bin`. The measurement command builds both shared libraries in temporary directories. Choose a fresh output directory for each machine or session.

```sh
python -m comparisons.measure_checkpoints data runs/checkpoint-timing-local
python -m comparisons.timing_report runs/checkpoint-timing-local
python -m comparisons.measure_checkpoints data runs/checkpoint-timing-80-local --block-size 80
python -m comparisons.timing_report runs/checkpoint-timing-80-local
```

To check the published measurements with Python 3.11 or newer, run `python -m comparisons.timing_report` and `python -m comparisons.timing_report comparisons/checkpoint-timing-80` from the repository root. Each command reads the paired query times, verifies the order and both builds’ result fingerprints against the historical neighbours and search work, and rebuilds the tables.

In the raw files, `first` identifies the build that ran first for that query's group. In `rounds.csv` it identifies the round's opening build. Each summary shows the median of the eight within-round percentage changes. Dividing the marginal medians in adjacent columns estimates a different quantity.

| Evidence | Full passes | 80-query groups |
| --- | --- | --- |
| Results by round | [CSV](checkpoint-timing/rounds.csv) | [CSV](checkpoint-timing-80/rounds.csv) |
| Individual query times, in nanoseconds | [Compressed CSV](checkpoint-timing/queries.csv.gz) | [Compressed CSV](checkpoint-timing-80/queries.csv.gz) |
| Hardware, build revisions and file hashes | [JSON](checkpoint-timing/run.json) | [JSON](checkpoint-timing-80/run.json) |
