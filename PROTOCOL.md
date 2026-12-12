# Search experiment

## Question

How much work can a layered graph save by assigning a stopping point to each
query? Stable results at two successive checkpoints and the distance of the
nearest unexplored node are observable at query time. They can signal that the
current neighbors are good enough. The signal is a heuristic. Exact search
supplies its empirical error.

## Data and split

Use the published ANN-Benchmarks SIFT file: one million 128-dimensional image
descriptors, ten thousand official queries and their exact neighbor lists.
Verify that all descriptor components round-trip through unsigned bytes. With
NumPy's PCG64 seed 20261201, permute the official queries once. The first 2,000
are calibration data and the remaining 8,000 are the holdout. Both graph
implementations index the entire original corpus in row order. Keep each
query's original ID and publish the split hashes.

## Index and policies

Use degree M=16, construction breadth 80 and one CPU thread per index. Use
seed 731 for the custom hierarchy and the Faiss release's default construction
RNG. The custom implementation owns the graph representation, diversity
pruning, two heaps, greedy descent, visited stamps, and expansion policies.
Faiss HNSWFlat uses float32 storage for the same values. Count both stored
descriptors and adjacency bytes when comparing index sizes.

* Exact squared-L2 retrieval checks the official boundary and supplies a
  latency reference on a fixed 200-query subset. Independently check the
  published top-ten boundary on all 10,000 queries with Faiss IndexFlatL2.
* Fixed-ef uses ordinary HNSW stopping on the custom graph.
* Fixed-expansion search expands exactly the prescribed number of base-layer
  nodes when the frontier is large enough.
* Adaptive search checks every 12, 24, 48, 96 and 192 expansions. Stop when
  the top-ten IDs are unchanged from the previous checkpoint and the nearest
  queued node is sufficiently farther away than the tenth result. The gap
  ablation uses that same distance criterion on its own. Both have a ceiling
  of 192 expansions.
* Faiss HNSWFlat is an independent implementation baseline.

Fixed budgets for calibration: 10, 16, 24, 32, 48, 64, 96, 128, 192 and 256.
Relative gap thresholds: 0, .02, .05, .10, .16, .24, .36, .55, .85, 1.2.
For each family and target recall (.90, .95, .98), choose the least mean
distance work among calibration settings reaching the target. Resolve ties
by lower p95 latency, then the setting name. If the target is unattainable,
mark it and use the highest observed calibration recall for that family.
Freeze the selection before measuring holdout performance.

## Measurement and interpretation

The primary metric credits distinct returned points at or inside the exact
tenth-neighbor radius. Also report ordinary ID recall to expose ties.
Use warmed, single-query calls from one Python process with preallocated return
buffers. Prepare input pointers outside the timed call. Report median and p95
latency, distance evaluations, serialized index size, build duration and actual
holdout recall. Record per-query observations, including the selected policy's
expansion count. Use three passes in reproducibly shuffled policy order on the
holdout. Summarize the median time for each query over those passes. Save the
unrounded measurements for audit.

Pair each adaptive comparison by query; report bootstrap intervals for recall
and distance-work differences. Reserve matched-recall performance comparisons
for absolute holdout recall gaps of at most 0.002. Publish every preselected
operating point, including target misses. Validate artifact summaries from the
per-query results separately from the timed run.

## Corpus-only structural audit and repair

After the initial experiment, a traversal of every permitted downward path found
six database rows outside the reachable graph. The repair is deterministic and
uses only indexed descriptors. Sealing an index records inaccessible rows and
adds their exact distances to every query. A depleted component that yields
fewer than the requested number of answers triggers an exhaustive cardinality
fallback. The six checks count toward both work and latency. Calibration targets,
threshold grids, baseline builds and query splits follow the original protocol.
The reported final timings cover the repaired implementation.

## Paired outcomes behind average recall

For each validation-selected recall target, pair the adaptive policy's 8,000 holdout results with native fixed-width search, Faiss HNSW and a fixed expansion budget using the same query IDs. Cross-tabulate the change in exact-radius top-ten hits (fewer, equal or more) and in distance calls (fewer, equal or more). Count the queries in each of the nine mutually exclusive cells. Report mean distance change, total recovered hits and p95 latency alongside the counts. These comparisons describe the registered operating points; the same target can yield different achieved recalls.
