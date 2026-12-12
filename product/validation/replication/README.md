# How much is adaptive exploration worth at equal distance cost?

On 3,072 held-out digit queries, the graph’s adaptive policy recovered **99.572%** of true top-ten distances. A query-blind mixture with the same 337.09 mean distance calls recovered **99.445%**. The paired difference was **+0.128 percentage points**, with a 95% query-bootstrap interval of +0.039 to +0.217. The effect was positive for all three graph seeds.

A learned continuation rule reached the 99.5% calibration target on each graph. It reached **99.480%** on held-out queries and gained only +0.039 points against its own matched mix. Its interval of −0.035 to +0.109 points crosses zero. These results favour the existing adaptive rule for this corpus.

### A separate MNIST index

The project already reports UCI Optdigits and SIFT experiments. This comparison uses [MNIST](https://github.com/cvdfoundation/mnist), the handwritten digits of Yann LeCun, Corinna Cortes and Christopher J.C. Burges. The script verifies both image hashes from Google’s CVDF mirror. It contains the exact [train](https://storage.googleapis.com/cvdf-datasets/mnist/train-images-idx3-ubyte.gz) and [test](https://storage.googleapis.com/cvdf-datasets/mnist/t10k-images-idx3-ubyte.gz) URLs. No images or digit labels are included.

- Sample without replacement using independent NumPy permutations of the official partitions. Use 16,000 train images for the index, 1,024 test images for calibration, then 3,072 further test images for evaluation. Floor each 2-by-2 block mean to a byte, yielding 196 dimensions. A rebuild rejects exact descriptor overlap between the index and query sets.
- Build the repository’s [C++ index](https://github.com/limingrui679-design/adaptive-graph-search/tree/9eba0d5a8bc707cdfb03c09ea29f44fc3a7a10d7/src) with degree 12, construction width 96 and seeds 7, 37, 101. Each sealed graph had zero exact-tail descriptors. Exhaustive squared Euclidean search supplies the tenth distance. Any distinct returned ID at or below that distance earns one of ten credits. A separate NumPy sweep checks 64 cutoffs.
- Evaluate fixed expansion counts 24, 32, 34, 35, 36, 48, 64 and 96 on every query, plus the existing adaptive policy with a 0.08 relative gap, first checkpoint at 12 and cap of 96. The 34–36 controls refine the original 32–48 bracket after an initial run. They make the comparison more local. Every adaptive result must match the cost and score of a corresponding fixed prefix.

### Learning which queries merit another 24 expansions

On each graph, form a four-by-four grid using calibration quartiles of first-to-tenth squared-distance ratio and distance calls after 24 expansions. For each cell, add 32 calibration-average observations to both the recovered-neighbour and extra-work totals. Sort cells by the resulting gain per additional call. Continue the smallest prefix of those cells needed for 99.5% calibration recall. Freeze the cut points and selected cells before evaluation. Held-out inputs to routing come only from the 24-expansion state. This offline replay prices a continuation as the cumulative 48-expansion path, assuming search state is retained.

For each policy, interpolate the two adjacent fixed work budgets that bracket its mean call count. With fixed costs L and H, the higher budget has probability (target − L) / (H − L), independent of query identity. We compute the expected score exactly. Both primary matches use 35 and 36 expansions. The comparison uses held-out work, so it describes the cost frontier after measurement. It does not set a prospective deployment threshold.

Each of 4,096 bootstrap samples resamples whole query IDs with replacement, keeps all policies and seeds paired, and recomputes the cost match. Percentiles condition on these graphs and calibration samples. Distance calls leave out controller overhead and memory access time.

### Reproduce

Run from the graph repository root with Python 3.10+, NumPy (tested with 2.1.3) and, for the second command, a C++20 compiler. The offline command checks the source hashes, trace invariants, calibration, cost matching, bootstrap and complete output. The second also regenerates the C++ measurements from the verified raw images and compares their decompressed digest.

```sh
python3 -B product/validation/replication/experiment.py --root . --check
python3 -B product/validation/replication/experiment.py --root . --cache "$(mktemp -d)" --record --check
```

The compressed CSV has one integer row per graph and query. Columns are graph seed, query index, exact tenth distance, first and tenth distances at 24 expansions, followed by (distance calls, credited hits) for each fixed count in order and finally the adaptive policy.
