# External retrieval check on handwritten digits

Freeze the SIFT graph parameters at 16 links, construction width 80 and seed 731. Use the published 98%-target fixed HNSW width 128, adaptive gaps 0 and 0.16 with budget 192, and full 192-step expansion. All return ten neighbours. Build one graph from all 3,823 training vectors in source order. Evaluate every one of the 1,797 official test queries. The training and test sets were contributed by different groups of writers (30 and 13). Remove the digit class from each vector before indexing.

Independently score retrieval by computing every squared Euclidean distance from the test vector to the training set. Report top-ten radius recall and ID recall, breaking tied reference distances by ascending training row. Count the number of queries below full radius recall and graph distance calls. This is a fixed-parameter transfer test on a smaller, 64-dimensional corpus. Timings and classification accuracy are outside the experiment.

## Data

E. Alpaydin and C. Kaynak (1998), [Optical Recognition of Handwritten Digits](https://doi.org/10.24432/C50P49), UCI Machine Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The two compressed CSV files preserve the contents of `optdigits.tra` and `optdigits.tes` from the [official ZIP](https://archive.ics.uci.edu/static/public/80/optical+recognition+of+handwritten+digits.zip). ZIP SHA-256: `0d7b054fea010270e9b3f06411c654c5e59547732ad626381980baffe0a23fb0`. Attribution and data licensing apply to the two data files separately from the code license.
