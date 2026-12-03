<h1 align="center">Adaptive Graph Search</h1>

<p align="center"><a href="https://limingrui679-design.github.io/adaptive-graph-search/"><strong>Open the results explorer</strong></a> · <a href="comparisons/README.md">Reference comparison</a> · <a href=".github/workflows/verify.yml">Verification</a></p>

How much of a similarity graph should a search explore for a particular query?
This C++20 project builds a layered nearest-neighbor index and tests a stopping
rule that can assign different amounts of work to different image descriptors.
It compares that rule with fixed search widths, fixed expansion budgets,
a gap-only ablation, Faiss HNSWFlat and exact search on SIFT1M.

At the 98% target, adaptive stopping recovered 98.14% of the ten nearest
neighbors on 8,000 held-out queries. Fixed HNSW on the same graph recovered
98.17%. The adaptive policy used 1,789 distance calculations per query on
average to the fixed policy's 1,932. Fixed HNSW had the lower p95 latency,
178 µs versus 341 µs. The trade-off varied by query. On the 2,726 that
used the full adaptive budget, adaptive recall reached 97.92% against 96.13%
for fixed HNSW, at about twice its median latency on those same queries.

[Results and paired comparisons](results/REPORT.md) · [Experiment protocol](PROTOCOL.md) · [Per-query observations](results/observations/) · [Release verification](REVIEW.md)

![Held-out SIFT1M recall versus mean distance evaluations for the registered search policies](results/holdout-frontier.png)

## How the search works

Insertion samples a level, descends greedily, searches for possible neighbors
and prunes redundant edges by distance. The base layer has room for twice as
many links as the upper layers. The representation packs adjacency in
contiguous arrays. SIFT's descriptor components are integers that round-trip
exactly through one byte. The query distance uses an exact 32-bit sum of
squares. A portable implementation and an ARM NEON kernel use the same distance.

A query descends the hierarchy and opens a best-first search on its base
layer. At checkpoints the adaptive policy checks the ten current winners and
the distance to the closest queued candidate. When the winners remain stable
and that candidate lies sufficiently beyond the tenth neighbor, it stops.
Other queries keep their frontier and continue exploring. The held-out
experiment measures the errors this shortcut introduces.

Pruning directed edges can leave a descriptor outside every path from the
entry point. When construction finishes, the engine finds these descriptors
and includes their exact distances in each search. An independent traversal
and individual self-queries check the repair.

## Checking whether the nearest neighbours changed

The adaptive search can stop once its nearest neighbours have stabilised and the frontier clears the configured gap. Each candidate ID is visited once, and the top-k cutoff can only improve. A counter incremented on each successful heap admission therefore detects a change in the winning set in constant time per checkpoint. The previous implementation copied and sorted the IDs at every check.

On the 8,000 held-out SIFT1M queries, both tested gaps (0 and 0.16) reproduced every ordered neighbour ID, distance-call count and expansion count from the archived implementation. That is 160,000 matching ID positions across 16,000 runs on the same 8,000 queries. With the corpus and graph built as below, run `python -m comparisons.checkpoint_replay ./data`. [Query replay results](comparisons/checkpoint-replay.csv) · [Verification code](comparisons/checkpoint_replay.py)

Does the constant-time checkpoint make a whole query faster? On an Apple M4, alternating the two builds every 80 queries gave a 0.51% higher p95 latency at gap 0 and a 1.50% lower p95 at gap 0.16. The fixed-width control differed by 1.06%. Running a whole pass per build reversed the direction for both adaptive settings. These experiments establish matching search results and leave the end-to-end speed advantage open. [Paired timing experiment and raw measurements](comparisons/CHECKPOINT_TIMING.md)

**What does stopping early cost?** We replayed each adaptive query to its observed stopping depth with a fixed-expansion search, checked the ten IDs and both work counters, then ran that search through 192 expansions. At gap 0.16, continuation recovered 683 extra neighbours within the exact top-ten radius on 575 of 8,000 queries (+0.854 percentage points of recall), costing 7,023,294 more distance calculations. At gap 0 it recovered 2,285 neighbours on 1,427 queries (+2.856 points) at 9,355,462 more calculations. The [per-depth table](comparisons/stopping-cost.csv) reports changes in the returned IDs separately from gains in radius recall and gives the common full-budget reference for both settings. [Query-level IDs and costs](comparisons/fixed-192-continuation.csv.gz) · [Reproduction](comparisons/README.md#continue-the-same-search)

The same parameters were tested on an independent [UCI handwritten-digit corpus](comparisons/optdigits/README.md). Across 1,797 held-out digit queries, the gap-0.16 rule returned 17,961 of 17,970 possible radius hits at 239 distance calls per query. The fixed HNSW baseline returned all 17,970 at 534 calls per query.

## Run it

A C++20 compiler and Make are sufficient for core tests.

```sh
make all test
```

For the complete benchmark, use Python 3.11 or newer on a little-endian Linux
or macOS machine. The first run retrieves the 501 MiB publisher file. Allow
several gigabytes of storage for indexes, working matrices and results.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-benchmark.txt
python tools/reproduce.py ./data
```

The runner prints the new report directory. The following command checks the
committed measurements using NumPy alone.

```sh
python tools/verify.py results
```

To audit the committed results against the original descriptors, prepare the same
corpus and graph. A complete benchmark run already produces both. The auditor
also uses SciPy to traverse the graph independently.

```sh
make all
python tools/prepare.py ./data
build/ann build data/base.u8 data/graph.bin 16 80 731
python tools/verify.py results --data ./data
```

The binary also exposes the index directly. The prepared matrices start with
little-endian unsigned 32-bit row and dimension counts, followed by row-major
unsigned bytes. Query lists contain one zero-based query ID per line.

```sh
build/ann build data/base.u8 data/graph.bin 16 80 731
build/ann inspect data/base.u8 data/graph.bin
build/ann query data/base.u8 data/graph.bin data/queries.u8 data/test.ids 10 adaptive 192 0.10
```

## Sources and implementation

The graph follows the layered construction and diversified neighbor selection
described by Malkov and Yashunin. The adaptive stopping policy, graph storage,
evaluation code and validation split are implemented here. The independent
index baseline uses Faiss 1.13.2. Development and benchmark tooling were
prepared with Codex assistance. This repository distributes code and derived
measurements. The original descriptors are available from the benchmark publisher.

- [HNSW paper](https://arxiv.org/abs/1603.09320)
- [ANN-Benchmarks and the SIFT1M corpus](https://github.com/erikbern/ann-benchmarks#data-sets)
- [Faiss index reference](https://github.com/facebookresearch/faiss/wiki/Faiss-indexes)
