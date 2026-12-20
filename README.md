# Adaptive Graph Search

**[Live Demo · Vector search](https://ranked-retrieval.limingrui2.chatgpt.site/#graph)**  ·  [Source](product/public/)  ·  [Architecture & walkthrough](product/README.md)  ·  [Test runs](https://github.com/limingrui679-design/adaptive-graph-search/actions/workflows/product.yml)

Replay the same nearest-neighbour query under different stopping rules. See exactly which neighbours are lost to early stopping.

<details>
<summary>Preview on desktop and mobile</summary>

[![Adaptive Graph Search · Vector search on desktop](product/screens/desktop.png)](https://ranked-retrieval.limingrui2.chatgpt.site/#graph)

[Mobile view](product/screens/mobile.png) · [Reproduce these results](product/README.md#verification)

</details>

Which nearest-neighbour queries benefit from stopping early? This C++20 index searches one million SIFT image descriptors. Its adaptive policy checks whether the ten closest candidates have stabilised before deciding to explore more of the graph.

[**Explore 8,000 matched queries**](https://limingrui679-design.github.io/adaptive-graph-search/) · [Project guide](PROJECT_GUIDE.md) · [Search implementation](src/index.cpp)

![Held-out SIFT1M recall versus mean distance evaluations](results/holdout-frontier.png)

At the 98% recall target selected on validation data, adaptive search used **1,144,225 fewer distance calculations** than fixed-width search on the same graph. For 4,838 queries, it saved work with the same number of hits inside the exact top-ten radius. On another 436, it saved work and lost hits. Reducing calculations did not translate into lower tail latency on this benchmark: p95 was **341 µs for adaptive search and 178 µs for fixed-width search**. [Paired outcomes](showcase/paired.json) · [Benchmark report](results/REPORT.md)

**[Who benefits from a fixed search budget?](https://ranked-retrieval.limingrui2.chatgpt.site/?view=graph&budget=224&goal=9#graph)** · [Replication](product/decisions/README.md)

With 224 base distance calls per query on average, a shared budget helped 142 more queries reach eight hits and only two more reach nine. It left 187 fewer with all ten. Try a different target and inspect the paired outcomes.

## Which query deserves more work?

A resumable C++ cursor redistributes 32-distance blocks inside a fixed batch. On Kuzushiji-MNIST, the frontier-gap rule raised the top-ten hit rate from **91.428% to 94.194%** at equal total work. Across 9,216 query–seed pairs, 1,496 improved and 312 lost hits. It beat the digit-trained scheduler in all nine small-index comparisons. On the [million-vector index](comparisons/batch/SCALE.md), the same rule recovered **1,210 additional hits** at the primary budget. Of 8,000 queries, 376 crossed the nine-hit threshold and 374 fell below it.

[Inspect individual queries and losses](https://limingrui679-design.github.io/adaptive-graph-search/batches.html) · [Three collections, seven comparisons and independent reconstruction](comparisons/batch/)

## What if a correct answer arrives too late?

For the validation-selected 98% operating point, require nine of ten neighbours within **250 µs**. The adaptive rule passed **5,441 of 8,000** held-out queries and the fixed-width graph passed **7,423**. Of the paired queries, 105 passed only with adaptive search and 2,087 only with fixed width. Change the deadline, accuracy requirement or comparator to inspect where the result changes. [Compare deadline-qualified searches](https://limingrui679-design.github.io/adaptive-graph-search/#follow-up) · [Rebuild the paired table](comparisons/query_service.py)

## Would the same deployment choice work on a second host?

At 250 µs and nine required hits, fixed-width search served **2,353 more queries** on the macOS runner. Adaptive search served **614 more** on the Linux runner. Both hosts rebuilt the same graph, returned the same ordered neighbours per method and favoured fixed width for p95 latency. The deadline fell in different parts of the latency distributions. [Inspect the crossover and the timing sensitivity](comparisons/PORTABILITY.md) · [Paired queries](comparisons/hosts/paired.json)

## Run it

Build the C++20 index and run its tests with `make all test`. Recheck the committed results with `python tools/verify.py results` (requires NumPy). [Complete benchmark setup](PROJECT_GUIDE.md#run-it)

<a id="how-the-search-works"></a>[How the search works](PROJECT_GUIDE.md#how-the-search-works) · <a id="checking-whether-the-nearest-neighbours-changed"></a>[Checkpoint equivalence and timing](PROJECT_GUIDE.md#checking-whether-the-nearest-neighbours-changed) · <a id="sources-and-implementation"></a>[Data and references](PROJECT_GUIDE.md#sources-and-implementation)
