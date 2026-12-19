# Can an 8,000-query decision travel to another machine?

The original experiment found that the adaptive rule used fewer distance
evaluations but served fewer qualifying queries at 250 µs than fixed-width
search. Does that ordering persist after a fresh index build on each host?
This is a paired deployment check of the two native policies chosen for
98% validation recall. The selection and cutoffs precede these hardware runs.

## Protocol

1. On each host fetch [SIFT1M](https://ann-benchmarks.com/sift-128-euclidean.hdf5).
   Verify its [published file identity and frozen split](../results/source.json).
   Build the million-row graph from scratch with degree 16, construction
   width 80 and seed 731. Require a byte match for the graph, both descriptor
   matrices and both ID lists against the [earlier experiment](checkpoint-timing-80/run.json).
2. Compare adaptive stopping (gap 0.16, up to 192 expansions) to fixed HNSW
   (width 128). Both answer exactly the same queries on the same loaded graph.
   Check every ordered result ID, expansion count and distance count against
   the original release. Re-score all returned neighbours against the official
   tenth distance, using integer arithmetic. Calibration stays closed.
3. One thread, one graph and one shared scratch space. For each of four
   permutations, time both methods on consecutive groups of 80 queries.
   Alternate the opening method by group. Then replay the *same* permutation
   in the opposite order. Each query goes first four times per method.
   Warm each method with 256 disjoint calibration queries before each round.
   Time the native call and return of ten IDs. Exclude warmup, build, validation
   and logging. Retain all eight passes, including slow queries.
4. Primary outcome per host: the number of queries delivering at least nine
   of ten hits with median latency at most 250 µs. Report both directions of
   disagreement. Secondary checks use 100 and 500 µs, p50 and p95 of query
   medians, the range of per-pass counts and separate medians for each position
   in a group. Timing has no pass threshold. Correctness and completeness do.
5. Compare the *paired policy differences within each host*. Repeated passes
   on the same queries measure timing sensitivity. Two hosted machines cannot
   identify a causal effect of processor architecture or a production SLA.
   Their compiler, OS and contention can all differ. The [original run](../results/REPORT.md)
   used three passes with a different scheduling protocol and stays separate.

## Rebuild

From a clean checkout, install the benchmark dependencies and run the following
commands with a new output path. The first command downloads about 525 MB.

```sh
python tools/prepare.py data
make -B all test
build/ann build data/base.u8 data/graph.bin 16 80 731
python -m comparisons.hardware measure data runs/this-host
python -m comparisons.hardware check runs/this-host
```

The checker uses the standard library and the repository's frozen observations.
Run it without the large source file to verify the release summaries.
