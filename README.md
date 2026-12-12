# Adaptive Graph Search

Which nearest-neighbour queries benefit from stopping early? This C++20 index searches one million SIFT image descriptors. Its adaptive policy checks whether the ten closest candidates have stabilised before deciding to explore more of the graph.

[**Explore 8,000 matched queries**](https://limingrui679-design.github.io/adaptive-graph-search/) · [Project guide](PROJECT_GUIDE.md) · [Search implementation](src/index.cpp)

![Held-out SIFT1M recall versus mean distance evaluations](results/holdout-frontier.png)

At the 98% recall target selected on validation data, adaptive search used **1,144,225 fewer distance calculations** than fixed-width search on the same graph. For 4,838 queries, it saved work with the same number of hits inside the exact top-ten radius. On another 436, it saved work and lost hits. Reducing calculations did not translate into lower tail latency on this benchmark: p95 was **341 µs for adaptive search and 178 µs for fixed-width search**. [Paired outcomes](showcase/paired.json) · [Benchmark report](results/REPORT.md)

## Run it

Build the C++20 index and run its tests with `make all test`. Recheck the committed results with `python tools/verify.py results` (requires NumPy). [Complete benchmark setup](PROJECT_GUIDE.md#run-it)

<a id="how-the-search-works"></a>[How the search works](PROJECT_GUIDE.md#how-the-search-works) · <a id="checking-whether-the-nearest-neighbours-changed"></a>[Checkpoint equivalence and timing](PROJECT_GUIDE.md#checking-whether-the-nearest-neighbours-changed) · <a id="sources-and-implementation"></a>[Data and references](PROJECT_GUIDE.md#sources-and-implementation)
