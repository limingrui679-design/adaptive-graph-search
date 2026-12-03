# External retrieval check on handwritten digits

Freeze the SIFT graph parameters at 16 links, construction width 80 and seed 731. Use the published 98%-target fixed HNSW width 128, adaptive gaps 0 and 0.16 with budget 192, and full 192-step expansion. All return ten neighbours. Build one graph from all 3,823 training vectors in source order. Evaluate every one of the 1,797 official test queries. The training and test sets were contributed by different groups of writers (30 and 13). Remove the digit class from each vector before indexing.

Independently score retrieval by computing every squared Euclidean distance from the test vector to the training set. Report top-ten radius recall and ID recall, breaking tied reference distances by ascending training row. Count the number of queries below full radius recall and graph distance calls. This is a fixed-parameter transfer test on a smaller, 64-dimensional corpus. Timings and classification accuracy are outside the experiment.

## Data

E. Alpaydin and C. Kaynak (1998), [Optical Recognition of Handwritten Digits](https://doi.org/10.24432/C50P49), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The two compressed CSV files preserve the contents of `optdigits.tra` and `optdigits.tes` from the [official ZIP](https://archive.ics.uci.edu/static/public/80/optical+recognition+of+handwritten+digits.zip). ZIP SHA-256: `0d7b054fea010270e9b3f06411c654c5e59547732ad626381980baffe0a23fb0`. Attribution and data licensing apply to the two data files separately from the code license.

## Results and reproduction

| Policy | Hits inside the exact radius / 17,970 | Queries missing at least one | Distance calculations per query |
| --- | ---: | ---: | ---: |
| Fixed HNSW, width 128 | 17,970 | 0 | 533.69 |
| Adaptive, gap 0 | 17,931 | 35 | 223.57 |
| Adaptive, gap 0.16 | 17,961 | 9 | 239.31 |
| Fixed 192 expansions | 17,970 | 0 | 690.58 |

The gap-0.16 rule recovered 99.95% of the neighbours inside the exact boundary and used 55.16% fewer distance calls than fixed HNSW. All nine missed neighbours came from different queries. The extra work obtained perfect recall on this test set for both fixed policies. Work savings and errors are specific to this split and graph.

From the repository root, run the commands below using Python with NumPy installed. The optional output records all 7,188 query–policy pairs.

```sh
make all
python -m comparisons.optical_digits --observations /tmp/optdigits-observations.csv.gz
```

[Summary CSV](results.csv) · [Per-query results](observations.csv.gz) · [Benchmark source](../optical_digits.py)
