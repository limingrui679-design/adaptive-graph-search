# Who should get the next 32 distances?

[Inspect any of the 82,944 matched query–seed–budget rows](https://limingrui679-design.github.io/adaptive-graph-search/batches.html) · [Fixed protocol](PLAN.md) · [Summary CSV](../../showcase/batches.csv)

A search can stop halfway through a neighbour list. Its unused work can buy another query more time to resolve an ambiguous candidate. Does a scheduling rule trained on digits still assign that work well when the images change?

**[Million-vector follow-up](SCALE.md)** · The gap rule recovered 1,210 more hits on SIFT1M at the primary budget. Only two more queries met a nine-hit minimum. At the lowest budget one of the three transferred tables finished ahead of gap.

## Main comparison

At 224 base calls per query on average, the transferred policy beat equal work on both external collections. A simpler rule that ranks the current frontier gap won every collection–budget comparison among the policies available at query time. I would start with that rule for these workloads. The gap comparison is descriptive. The pre-specified transfer contrast is shown separately.

| Collection | Equal | MNIST transfer | Transfer minus equal, pp (95% interval) | Gap | Gap minus equal, pp (95% interval) | Hindsight |
|---|---:|---:|---:|---:|---:|---:|
| MNIST, held-out source | 98.194% | 98.870% | +0.676 [0.585, 0.769] | 99.148% | +0.954 [0.834, 1.072] | 99.327% |
| Fashion-MNIST | 99.157% | 99.553% | +0.396 [0.305, 0.500] | 99.630% | +0.473 [0.373, 0.589] | 99.678% |
| Kuzushiji-MNIST | 91.428% | 93.689% | +2.261 [2.084, 2.444] | 94.194% | +2.766 [2.549, 2.987] | 95.452% |

Each percentage counts returned neighbours within the true tenth-neighbour radius, including boundary ties. Each row pools the same 3,072 queries across three graph seeds, or 92,160 result slots. The percentile intervals resample 96 matched batches 4,096 times, keeping the three graphs together. They describe batch variation within a collection, conditional on the fixed training and calibration data. No adjustments for multiple comparisons were used.

**Who loses?** On Kuzushiji, gap recovered 2,549 additional hits across the three seeds (+868, +921, +760) with 2,567,347 total distance calls under each rule. Of 9,216 query–seed pairs, 1,496 gained hits and 312 lost hits. With a nine-hit minimum, 612 crossed upwards and 59 fell below it. Fashion had 308 gains and 20 losses, with 73 upward crossings and zero downward crossings. Choose the operating point with a tail requirement in mind. These counts say nothing about elapsed time, which includes queue, memory and scheduler costs.

## What changes at runtime

1. [Cursor](cursor.hpp) preserves the active vertex, unread adjacency suffix, best ten, frontier and visited mask. It counts the entry, every upper-level comparison and the exact tail. These vary by query but are identical across policies. New base-layer comparisons consume a shared quota, even mid-list.
2. [Runner](runner.cpp) schedules 32 queries with a floor of 96 and a ceiling of 320 new base distances each. The gap rule selects the smallest ratio of nearest unfinished distance to current tenth distance, using squared distances. The learned alternative estimates the best average gain per future block from current state alone. The one-step comparator uses the next block only. Ties favour less work, then earlier position.
3. [Study](study.py) calibrates on the first 1,024 digit queries per graph seed. Their tables are frozen before scoring clothing or Japanese characters. Each target's first 1,024 queries serve only its local-fit comparator. All other queries form 96 test batches. The random control averages all permutations of the transferred work amounts within each batch. Dynamic programming gives the maximum possible hits over all legal assignments with knowledge of future results.
4. [Independent check](audit.py) reads the graph, identifies otherwise unreachable points using SciPy, recomputes exhaustive squared distances and reconstructs all 294,912 prefixes. It checks the complete ordered result IDs, work, frontier, admissions, radii and scores. The native runner also checks the original search at a fixed expansion endpoint and compares five policies against Python schedules at three budgets.

## Reproduce from the repository root

Install the [benchmark dependencies](../../requirements-benchmark.txt) for the full suite. The batch tools alone use NumPy and SciPy. Use Python 3.11+ and a little-endian C++20 machine.

~~~sh
make all test
python -m unittest discover -s tests -p test_batch.py
python -m comparisons.batch.study
python -m comparisons.batch.view
~~~

The offline path reads nine gzip files with one ordered row per query and checkpoint (96 to 320, step 32). It recomputes priorities, schedules, the upper bound, intervals, all aggregate reports, the CSV and the explorer payload. [Row and decision hashes](results/checks.json) cover the decompressed data, priority values and byte-encoded schedules.

~~~sh
python -m comparisons.batch.prepare data/batch
python -m comparisons.batch.study --cache data/batch
python -m comparisons.batch.audit data/batch
~~~

The rebuild downloads six checksum-pinned IDX files, recreates all nine graphs and checks each native assignment against the archived prefix for that query. Only use the study's and view's optional `--write` flags to regenerate a release, in that order. A raw cache is required for the study writer.

## Sources and scope

* [MNIST](https://github.com/cvdfoundation/mnist) by LeCun, Cortes and Burges.
* [Fashion-MNIST](https://github.com/zalandoresearch/fashion-mnist) by Xiao, Rasul and Vollgraf, Zalando Research.
* [Kuzushiji-MNIST](https://github.com/rois-codh/kmnist) by Clanuwat et al., ROIS-DS Center for Open Data in the Humanities, CC BY-SA 4.0. See [the authors' dataset attribution](https://codh.rois.ac.jp/kmnist/).

Each corpus supplies its own graph and queries. We downsampled 28×28 grayscale images to 14×14 by averaging 2×2 blocks and flooring, took 16,000 training images and selected 4,096 distinct test vectors outside the database. The [manifest](results/inputs.json) records input and graph fingerprints. The public rows contain search statistics. Image pixels and class labels are absent. All three collections use the same representation and scale. Testing another vector dimension or client latency needs a separate experiment.
