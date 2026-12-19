# Can an 8,000-query decision travel to another machine?

The original experiment found that the adaptive rule used fewer distance
evaluations but served fewer qualifying queries at 250 µs than fixed-width
search. Does that ordering persist after a fresh index build on each host?
This is a paired deployment check of the two native policies chosen for
98% validation recall. The selection and cutoffs precede these hardware runs.

## The 250 µs decision reversed

Two fresh builds reproduced the graph byte for byte. Every pass also
reproduced every ordered top ten, distance count and expansion count for
each policy. The adaptive search used 1,144,225 fewer distance evaluations
and recovered 78,513 of 80,000 possible hits, compared with 78,537 for
fixed width. The two latency distributions responded differently to the host.

| Runner and policy | Median µs | p95 µs | Pass at 100 µs | Pass at 250 µs | Pass at 500 µs |
|---|---:|---:|---:|---:|---:|
| [Apple M1 virtual](hosts/macos/run.json), adaptive | 174.69 | 412.07 | 2,014 | 5,067 | 7,606 |
| Apple M1 virtual, fixed | 170.92 | 236.49 | 156 | **7,420** | 7,711 |
| [AMD EPYC 9V74](hosts/ubuntu/run.json), adaptive | 205.87 | 433.61 | 1,303 | **5,157** | 7,771 |
| AMD EPYC 9V74, fixed | 243.57 | 288.11 | 9 | 4,543 | 7,730 |

The last three columns count distinct queries meeting both the deadline and the
nine-hit minimum. At 250 µs the Mac recorded 172 adaptive-only successes
and 2,525 fixed-only successes. Linux recorded 1,503 and 889. The largest
shifts were 1,572 queries moving from fixed only to neither, and 1,333
moving from both to adaptive only. Just 93 flipped directly from fixed only
to adaptive only, and four did the reverse. [All 16 transitions](hosts/paired.json)

In each of the eight passes, the fixed policy led by 1,284–1,881 on the
Mac, while adaptive led by 389–831 on Linux. Taking medians only when a
policy went first, or only when it went second, kept each host's direction.
These per-pass counts can differ from the primary comparison, which first
computes each query's median across all eight passes.

**How much timing error would erase the lead?** As a follow-up, hold hits
fixed and allow every measured query median to move by at most *e*
nanoseconds. The smallest possible winning margin counts the leader's
qualifying queries at 250,000 − *e* and subtracts the other policy's at
250,000 + *e*. Delaying every winner and advancing every challenger together
attains this bound. A binary search finds the first whole nanosecond at
which the margin can reach zero or less. On the Mac this required **61,979 ns**.
On Linux it took **6,712 ns**. Both margins were still one query at the
preceding nanosecond. This is a worst-case sensitivity analysis. It gives
no probability to the perturbation.

[Source run and both build logs](https://github.com/limingrui679-design/adaptive-graph-search/actions/runs/50502803527)
· [Mac timings](hosts/macos/timings.csv.gz) and [summary](hosts/macos/summary.json)
· [Linux timings](hosts/ubuntu/timings.csv.gz) and [summary](hosts/ubuntu/summary.json)
· [Sensitivity implementation](host_shift.py) and [exhaustive small cases](../tests/test_host_shift.py)

Run `python -m comparisons.host_shift` to reconstruct both summaries and
the paired table from the archived timings. Use the following protocol
to measure another machine.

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
