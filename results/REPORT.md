# SIFT1M results

Each row uses a policy selected on 2,000 separate calibration queries. Each graph searches all one million indexed descriptors. The held-out evaluation uses 8,000 official queries and three single-threaded timing passes.

| Calibration target | Method | Budget / gap | Validation recall | Holdout recall | ID recall | Median µs | p95 µs | Mean distances |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 90% | Adaptive (stability + gap) | gap 0 | 96.26% | 96.14% | 96.06% | 128.2 | 370.9 | 1,492 |
| 90% | Fixed HNSW ef | 48 | 92.86% | 92.72% | 92.62% | 60.7 | 81.6 | 904 |
| 90% | Faiss HNSWFlat | 48 | 93.52% | 93.19% | 93.09% | 171.2 | 236.8 | 942 |
| 90% | Fixed expansions | 48 | 92.19% | 91.94% | 91.85% | 85.6 | 112.0 | 872 |
| 90% | Gap only | gap 0.1 | 92.78% | 92.84% | 92.75% | 87.9 | 195.9 | 902 |
| 95% | Adaptive (stability + gap) | gap 0 | 96.26% | 96.14% | 96.06% | 128.2 | 370.9 | 1,492 |
| 95% | Fixed HNSW ef | 64 | 95.07% | 95.00% | 94.92% | 74.5 | 97.4 | 1,119 |
| 95% | Faiss HNSWFlat | 64 | 95.57% | 95.39% | 95.31% | 207.6 | 295.4 | 1,163 |
| 95% | Fixed expansions | 96 | 97.17% | 97.03% | 96.95% | 157.2 | 207.9 | 1,516 |
| 95% | Gap only | gap 0.16 | 97.06% | 97.10% | 97.02% | 126.8 | 327.5 | 1,374 |
| 98% | Adaptive (stability + gap) | gap 0.16 | 98.08% | 98.14% | 98.06% | 157.9 | 341.5 | 1,783 |
| 98% | Fixed HNSW ef | 128 | 98.24% | 98.17% | 98.10% | 145.8 | 195.7 | 1,926 |
| 98% | Faiss HNSWFlat | 128 | 98.52% | 98.41% | 98.34% | 439.2 | 564.0 | 1,989 |
| 98% | Fixed expansions | 128 | 98.22% | 98.12% | 98.05% | 190.1 | 245.3 | 1,913 |
| 98% | Gap only | gap 0.24 | 98.83% | 98.84% | 98.77% | 228.6 | 357.2 | 2,118 |

## Build and exact-search reference

- Custom graph plus descriptors: 254.0 MiB. Graph construction took 87.9 seconds.
- Faiss graph with float32 descriptors: 625.9 MiB. Construction took 269.8 seconds.
- Independent exact search checked the official tenth-neighbor radius on all 10,000 queries. The fixed 200-query latency sample had a median of 14.51 ms and a p95 of 15.49 ms.
- Host: Apple M4, 1 search thread. Size is serialized index plus stored descriptors. Shared libraries, process overhead and reusable query scratch are additional.

Separate warmed processes added 260.3 MiB of resident memory for the custom graph and 636.9 MiB for Faiss. The measurements include query scratch, result buffers and allocator effects after 128 warm-up queries.

## When does adaptivity help?

A comparison below meets the matched-recall criterion when the two measured holdout recalls are within 0.2 percentage points. Differences equal adaptive minus comparator. Brackets give 95% paired bootstrap intervals across queries.

| Target | Comparator | Recall difference (pp) | Distances per query, difference [95% interval] | Matched recall |
|---:|---|---:|---:|---|
| 90% | Fixed HNSW ef | +3.42 | +588 [+569, +607] | no |
| 90% | Faiss HNSWFlat | +2.95 | +549 [+531, +568] | no |
| 90% | Fixed expansions | +4.20 | +619 [+600, +639] | no |
| 90% | Gap only | +3.30 | +589 [+573, +607] | no |
| 95% | Fixed HNSW ef | +1.14 | +372 [+354, +391] | no |
| 95% | Faiss HNSWFlat | +0.75 | +328 [+310, +347] | no |
| 95% | Fixed expansions | -0.89 | -24 [-42, -6] | no |
| 95% | Gap only | -0.97 | +118 [+101, +135] | no |
| 98% | Fixed HNSW ef | -0.03 | -143 [-158, -127] | yes |
| 98% | Faiss HNSWFlat | -0.27 | -206 [-220, -190] | no |
| 98% | Fixed expansions | +0.02 | -130 [-145, -114] | yes |
| 98% | Gap only | -0.70 | -335 [-349, -322] | no |

[Query stopping depths](stopping.csv) · [Paired intervals](paired.csv) · [All calibration settings](validation.csv) · [Holdout observations](observations/)
