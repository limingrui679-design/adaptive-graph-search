# SIFT1M results

Each row uses a policy selected on 2,000 separate calibration queries. Both graphs index the same one million descriptors. The held-out evaluation uses 8,000 official queries and three single-threaded timing passes.

| Calibration target | Method | Budget / gap | Validation recall | Holdout recall | ID recall | Median µs | p95 µs | Mean distances |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 90% | Adaptive (stability + gap) | gap 0 | 96.26% | 96.14% | 96.06% | 117.4 | 330.8 | 1,498 |
| 90% | Fixed HNSW ef | 48 | 92.86% | 92.72% | 92.62% | 62.0 | 84.3 | 910 |
| 90% | Faiss HNSWFlat | 48 | 93.52% | 93.19% | 93.09% | 167.4 | 229.2 | 942 |
| 90% | Fixed expansions | 48 | 92.19% | 91.94% | 91.85% | 87.8 | 115.2 | 878 |
| 90% | Gap only | gap 0.1 | 92.78% | 92.84% | 92.75% | 84.3 | 182.5 | 908 |
| 95% | Adaptive (stability + gap) | gap 0 | 96.26% | 96.14% | 96.06% | 117.4 | 330.8 | 1,498 |
| 95% | Fixed HNSW ef | 64 | 95.07% | 95.00% | 94.92% | 78.5 | 106.2 | 1,125 |
| 95% | Faiss HNSWFlat | 64 | 95.57% | 95.39% | 95.31% | 220.4 | 294.9 | 1,163 |
| 95% | Fixed expansions | 96 | 97.17% | 97.03% | 96.95% | 155.6 | 205.6 | 1,522 |
| 95% | Gap only | gap 0.16 | 97.06% | 97.10% | 97.02% | 125.4 | 319.6 | 1,380 |
| 98% | Adaptive (stability + gap) | gap 0.16 | 98.08% | 98.14% | 98.06% | 153.1 | 341.1 | 1,789 |
| 98% | Fixed HNSW ef | 128 | 98.24% | 98.17% | 98.10% | 134.3 | 177.8 | 1,932 |
| 98% | Faiss HNSWFlat | 128 | 98.52% | 98.41% | 98.34% | 415.1 | 542.7 | 1,989 |
| 98% | Fixed expansions | 128 | 98.22% | 98.12% | 98.05% | 188.2 | 245.7 | 1,919 |
| 98% | Gap only | gap 0.24 | 98.83% | 98.84% | 98.77% | 223.9 | 351.5 | 2,124 |

## Build and exact-search reference

- The custom graph and its descriptors occupy 254.0 MiB. Graph construction took 86.4 seconds.
- The Faiss index with float32 descriptors occupies 625.9 MiB. Construction took 266.3 seconds.
- Independent exact search checked the official tenth-neighbor radius on all 10,000 queries. The fixed 200-query latency sample had a median of 17.98 ms and a p95 of 23.78 ms.
- Measurements used 1 search thread on Apple M4. Size includes the serialized index and stored descriptors. Shared libraries, process overhead and reusable query scratch are additional.

Separate warmed processes added 270.0 MiB of resident memory for the custom graph and 635.9 MiB for Faiss. The measurements include query scratch, result buffers and allocator effects after 128 warm-up queries.

Directed traversal across the layers reaches 999,994 indexed rows. The remaining 6 rows are scored directly on every sealed-index query. The [topology report](topology.json) lists every affected row and its self-query outcome.

## When does adaptivity help?

A comparison below meets the matched-recall criterion when the two measured holdout recalls are within 0.2 percentage points. Differences equal adaptive minus comparator. Brackets give 95% paired bootstrap intervals across queries.

| Target | Comparator | Recall difference (pp) | Distances per query, difference [95% interval] | Matched recall |
|---:|---|---:|---:|---|
| 90% | Fixed HNSW ef | +3.42 | +588 [+569, +607] | no |
| 90% | Faiss HNSWFlat | +2.95 | +555 [+537, +574] | no |
| 90% | Fixed expansions | +4.20 | +619 [+600, +639] | no |
| 90% | Gap only | +3.30 | +589 [+573, +607] | no |
| 95% | Fixed HNSW ef | +1.14 | +372 [+354, +391] | no |
| 95% | Faiss HNSWFlat | +0.75 | +334 [+316, +353] | no |
| 95% | Fixed expansions | -0.89 | -24 [-42, -6] | no |
| 95% | Gap only | -0.97 | +118 [+101, +135] | no |
| 98% | Fixed HNSW ef | -0.03 | -143 [-158, -127] | yes |
| 98% | Faiss HNSWFlat | -0.27 | -200 [-214, -184] | no |
| 98% | Fixed expansions | +0.02 | -130 [-145, -114] | yes |
| 98% | Gap only | -0.70 | -335 [-349, -322] | no |

## Which queries used less work?

For the 98% target, the adaptive stopping depth groups the same held-out queries for both policies. Depth is known after running the adaptive policy. The table shows where it saved distance calculations and where it spent extra work.

| Expansions | Queries | Adaptive recall | Fixed ef recall | Adaptive distances | Fixed ef distances | Adaptive median µs | Fixed ef median µs |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 24 | 519 | 99.33% | 99.79% | 402 | 1,325 | 39.0 | 102.2 |
| 48 | 1,969 | 98.31% | 99.69% | 804 | 1,712 | 78.5 | 123.5 |
| 96 | 2,786 | 98.02% | 98.79% | 1,557 | 1,975 | 150.8 | 134.7 |
| 192 | 2,726 | 97.92% | 96.13% | 3,001 | 2,163 | 293.7 | 143.1 |

[Query stopping depths](stopping.csv) · [Costs within each cohort](cohorts.csv) · [Paired intervals](paired.csv) · [All calibration settings](validation.csv) · [Holdout observations](observations/)
