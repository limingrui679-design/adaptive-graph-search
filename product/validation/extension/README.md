# Measured search latency at equal recall

At 99.572% tie-aware recall at ten, adaptive search reduced typical latency on a single worker. The slower one in twenty calls took longer. This pattern survived both the cache perturbation and a separate calibration-only choice of baseline weights.

| Cache setup | Strategy | Median µs | 95th percentile µs |
|---|---|---:|---:|
| Identical query warmed | Mixed fixed budgets | 9.333 | 16.875 |
| Identical query warmed | Adaptive | 7.375 | 22.459 |
| 64 MiB sweep | Mixed fixed budgets | 35.791 | 70.667 |
| 64 MiB sweep | Adaptive | 32.667 | 82.542 |

## Run and comparison

The [MNIST replication](../replication/README.md) supplies a SHA-256-pinned query manifest and hashes for the original [digit images](https://github.com/cvdfoundation/mnist) by LeCun, Cortes and Burges. The C++20 runner builds three graphs from the same 16,000 descriptors using seeds 7, 37 and 101. It validates distance calls and top-ten credits against exact-search cutoffs for all calibration and timed calls. The fixed arms expand 36 or 48 nodes. The adaptive arm uses the published 0.08 gap and 96-expansion cap.

One Apple M4 machine with 24 GiB memory and Apple Clang 21.0.0 ran a single worker at -O3. For each graph, 1,024 calibration queries warmed the code and scratch buffers. Each of three passes shuffled 3,072 test queries. Every query then ran all six policy and cache combinations in random order. The steady clock surrounds the full graph search, including its stopping logic and result construction. Checking, printing and cache preparation run outside the interval. Warm calls immediately repeat the same policy and query. Swept calls follow a read from every 128-byte line of an independent 64 MiB buffer. This perturbs cache residency without asserting full eviction. CPU scheduling and external load were uncontrolled. No concurrent serving time was measured.

The fixed arms earned 91,674 and 91,932 credits on 92,160 test slots. Adaptive search earned 91,766. To compare at exactly equal **aggregate expected recall**, assign the higher budget probability (91,766 − 91,674) / (91,932 − 91,674), or 35.66%, independently of query identity. We weight whole empirical time distributions and take inverse cumulative quantiles. The weight uses test outcomes solely to describe the observed frontier.

A separate comparison sets the mixture using calibration credits alone. Its 52.94% high-budget probability achieved 99.621% test recall. Warm median and p95 were 9.750 and 17.625 µs. Swept median and p95 were 37.125 and 72.792 µs. The adaptive result is unchanged.

## Uncertainty

We resampled query IDs 1,024 times, keeping each query’s three seeds, three passes and all policies together. Recompute the matched mixture on each draw. In 1,013 draws the fixed policies bracketed adaptive recall. We omit the other 11 without extrapolation. Among supported draws the warm adaptive-minus-mixed difference had a 95% percentile interval of −2.57 to −1.29 µs for the median and +4.39 to +7.03 µs for p95. After sweeping the respective intervals were −5.00 to −0.88 and +8.67 to +16.75 µs. These intervals describe query sampling for this hardware run.

## Reproduce

From the adaptive-graph-search repository root with Python 3.10+ and NumPy (tested with 2.1.3), verify all 165,888 timings offline. A new run also needs a C++20 compiler and downloads two verified MNIST files to the requested cache. Fresh times go to a new path, and the command prints that machine’s estimates.

```sh
python3 -B product/validation/extension/experiment.py --root . --check
tmp=$(mktemp -d)
python3 -B product/validation/extension/experiment.py --root . --cache "$tmp" --record "$tmp/new.csv.gz"
```

The compressed CSV stores seed, zero-based pass, query ID, a six-digit execution permutation and six elapsed nanosecond counts. Positions 1–3 are warm 36, 48 and adaptive, followed by their swept counterparts. The check validates the manifest and graph source digests, each permutation, complete pairing, the decompressed timing digest and all published values. Numerical comparisons use unrounded counts.
