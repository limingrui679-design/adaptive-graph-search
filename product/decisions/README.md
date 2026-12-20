# Search decisions

## Which judgments reverse the ranking?

[Open the experiment](https://ranked-retrieval.limingrui2.chatgpt.site/?view=papers&case=4&count=3#papers) · [Pinned data and methods](https://github.com/limingrui679-design/exact-ranked-retrieval/tree/1b360b9e49ecd8d65829cd1bd291453c3214f094/results/rounds)

For each of six topics whose winner changed, hold both top-ten lists fixed. Use the longest available metadata strategy and assign one grade per paper across both lists. A label contributes gain 0, 1 or 3. The signed difference in discounted gain has the same direction as the normalized difference because both arms share a positive ideal score.

[review.py](review.py) adds each paper’s signed rank discounts across the two lists. To bound a lead, an unknown paper gets grade 2 for a negative coefficient and 0 otherwise. Revealing a grade increases this lower bound by a fixed amount. Sorting those increases yields a shortest sufficient set. An exhaustive check rebuilds both scores for every subset of newly judged papers. Three of the six reversals survive every remaining assignment of grades.

In round 4 on topic 26 the expanded query led by 0.280 nDCG@10 points in the early snapshot. Keywords led by 0.195 in the later snapshot. Among six new judgments, no pair settled the direction. Five of the 20 triples did. The order uses observed later grades and explains a past reversal. A prospective review queue would have to choose without those grades.

## Who benefits from a fixed search budget?

[Open the experiment](https://ranked-retrieval.limingrui2.chatgpt.site/?view=graph&budget=224&goal=9#graph) · [Pinned data and methods](https://github.com/limingrui679-design/adaptive-graph-search/tree/61b23850e8e14ba5a84ae1a7f64aa4ed55543ccd/comparisons/batch)

[service.py](service.py) replays the eight recorded search prefixes of each of 8,000 SIFT1M queries. Within each batch of 32, the ratio of the nearest unfinished distance to the current tenth distance decides who gets the next block of work. Exact fractions and a fixed tie order make the replay deterministic. Both schedules use the same total number of base distance calls. A hit lies inside the true tenth-neighbour radius, including boundary ties.

At a mean budget of 224, the ratio rule gained 1,210 hits. Its effect on the number of queries that met a minimum depends on the chosen threshold.

| Required hits | Gained | Lost | Net queries | Change in percentage points | 95% interval |
|---:|---:|---:|---:|---:|---:|
| 8 | 467 | 325 | +142 | +1.775 | +1.150 to +2.420 |
| 9 | 376 | 374 | +2 | +0.025 | −0.613 to +0.683 |
| 10 | 164 | 351 | −187 | −2.338 | −2.888 to −1.800 |

The 11-by-11 transition table pairs both outcomes for every query. Summing the ten net changes recovers the total hit difference. The percentile intervals draw 250 entire batches with replacement 4,096 times using seed 91751. This keeps competing queries together and estimates uncertainty for each threshold separately. All runs share one graph and the same query order.

## Reproduce the comparisons

Run these commands from `product/` with Python 3.11 or newer, Node 22+ and Chrome. The Python checks use the standard library.

```sh
python3 -B decisions/check.py
npm ci --ignore-scripts
npm test
npm run test:browser
```

Each repository verifies the bundled measurements against the underlying detail pages. The raw replay runs where the corresponding archive is present. To check the original files stored in a companion repository, point `--also` at its root.

For the [companion repository](https://github.com/limingrui679-design/exact-ranked-retrieval/tree/1b360b9e49ecd8d65829cd1bd291453c3214f094), run `python3 -B decisions/check.py --also ../../exact-ranked-retrieval` from the product directory if the repositories are siblings.

The `--write` flag updates the local measurement file after validation. Inspect the difference, then run `npm run record` to refresh file checksums. The browser suite checks controls, numerical outputs and return links at 320 and 1,280 pixels. Run `node decisions/browser.cjs --live` to repeat the selection tests on the public site.
