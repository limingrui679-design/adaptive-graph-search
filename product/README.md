# Adaptive Graph Search · Interactive edition

[Paper search](https://ranked-retrieval.limingrui2.chatgpt.site/#papers)  ·  [Vector search](https://ranked-retrieval.limingrui2.chatgpt.site/#graph)

Replay the same nearest-neighbour query under different stopping rules. See exactly which neighbours are lost to early stopping.

[![Vector search · desktop screenshot](screens/desktop.png)](https://ranked-retrieval.limingrui2.chatgpt.site/#graph)

## [Who benefits from a fixed search budget?](https://ranked-retrieval.limingrui2.chatgpt.site/?view=graph&budget=224&goal=9#graph)

With 224 base distance calls per query on average, a shared budget helped 142 more queries reach eight hits and only two more reach nine. It left 187 fewer with all ten. Try a different target and inspect the paired outcomes.

[![Interactive comparison](screens/decision.png)](https://ranked-retrieval.limingrui2.chatgpt.site/?view=graph&budget=224&goal=9#graph)

[Method, source records and replication](decisions/README.md)

## Try it

Replay SIFT1M query 8620 at a gap of 0.16, then 0.24. The first setting recovers eight of ten neighbours after 24 expansions. The second recovers ten after 96 expansions. The corresponding distance calculations rise from 420 to 1,351.

Paper search scores the local indexes in the browser. Vector search recomputes stopping decisions on recorded paths. Timings are available only for measured configurations.

<details>
<summary>Mobile view</summary>

<a href="https://ranked-retrieval.limingrui2.chatgpt.site/#graph"><img src="screens/mobile.png" alt="Vector search on a phone" width="315"></a>

</details>

## Architecture

```mermaid
flowchart TD
  A["Five recorded SIFT1M paths"] --> B["Replay fixed or adaptive budgets"]
  B --> C["Check hits against exact neighbours"]
  C --> D["Trace distance work and missed hits"]
  D --> E["Save locally, compare runs or export JSON"]
```

| Component | Responsibility |
| --- | --- |
| [Release manifest](release.json) | Maps each experiment to its research revision and records SHA-256 for every publicly served file. |
| [Engine](public/search.js) | Runs the calculations used in the experiment. |
| [Screen logic](public/app.js) | Maps input and scenario selections to the results shown on screen. |
| [Browser controls](public/studio.js) | Handles navigation, reset, local run history, comparisons, source links and export. |
| [Interaction tests](exercise.cjs) | Exercises this product’s controls and checks exported values. |

Open the [entry view](https://ranked-retrieval.limingrui2.chatgpt.site/#graph) and change one setting. Use **Save** to keep a run in this browser, then **Compare** to inspect a second configuration. **Export report** downloads settings, results and research revisions. The header’s **GitHub** link follows the active experiment.

The two views share navigation and report export. Text queries use local indexes, while vector search replays recorded SIFT1M paths. The [companion repository](https://github.com/limingrui679-design/exact-ranked-retrieval/tree/main/product) carries the same runnable files. Its [direct link](https://ranked-retrieval.limingrui2.chatgpt.site/#papers) opens the other experiment. Compare `release.json` across both repositories when updating this site.

## Verification

The suite checks 9,345 ranked lists **per backend** against a separate Python scorer and native work counters. Five graph traces each have two adaptive settings and three fixed budgets. A restrictive browser policy also exercises the JavaScript fallback.

[Text parity](verify.mjs) · [Graph replay](verify-graph.mjs) · [WebAssembly fallback](verify-browser.cjs) · [Technical notes](METHODS.md) · [Browser checks](browser.cjs) · [GitHub Actions](https://github.com/limingrui679-design/adaptive-graph-search/actions/workflows/product.yml)

From the repository root, start the app with the Python standard library. Serve the public directory only.

```sh
python3 -m http.server 8080 --bind 127.0.0.1 --directory product/public
```

Open [the local experiment](http://127.0.0.1:8080/#graph). The static site runs without an application server. For verification use Node.js 22 or later and Chrome in a separate terminal.

```sh
cd product
npm test
npm ci --ignore-scripts --no-audit --no-fund
npm run test:browser
```

`npm test` works offline with the checked-in references. Browser tests launch a temporary loopback server, check five widths from 320 to 1,440 pixels and open each tab in a fresh 414-pixel context. They exercise exports, saved runs and repository links. The [workflow](../.github/workflows/product.yml) runs on pull requests and pushes to `main`. Run `npm run verify:live` after deployment to repeat the browser checks and compare every published file with this snapshot.

## Rebuild the research inputs

The full release is already in [public/](public/). To regenerate research data, run `python3 restore.py` from this directory in a clean working copy. It checks out the revisions below into the ignored `.inputs/` directory, using the local Git object store when possible. Additional repositories or missing revisions require access to GitHub.

- [exact-ranked-retrieval at `1961741e`](https://github.com/limingrui679-design/exact-ranked-retrieval/tree/1961741e742c281fbf1a119f872677ffb8ed2488)
- [adaptive-graph-search at `71a59c4f`](https://github.com/limingrui679-design/adaptive-graph-search/tree/71a59c4f4baa8dd8b70f267f4c78efcd751f4ae4)

Use Python 3.11+, NumPy, h5py, SciPy and clang++. Follow [the reconstruction instructions](METHODS.md#reproduce) for the two indexes, native scorer, WebAssembly kernel and SIFT1M paths. Only a full graph reconstruction requires the large SIFT1M download.

Review any regenerated data and reference changes before running `npm run record`. Rerun both local checks before publishing the contents of `public/`. The checksum file identifies the release under test. Updating it does not publish a site.

## How to compare runs

Save a baseline in the relevant view, change one input and open **Compare**. Each saved column shows current minus saved for eligible measurements. Percentages use percentage points. A change in the comparison scope suppresses the arithmetic while retaining both observations. The exported JSON includes the reading guide, the relevant input changes and the signed differences.

- **Can we skip more work and keep the ranking?** Run one query against the exhaustive scorer, then switch to a skipping method. Compare the top results before counting additions. Fewer additions do not establish a latency improvement.
- **What did the extra search buy?** Keep the query fixed. Try another stopping gap, then compare hits and distance calls at the final step. Timing is reported only for measured settings.

## Which searches deserve more time?

A rule learned from earlier queries spends extra work on 855 searches. It saves 19.65% of distance calculations, yet recall falls from 98.83% in calibration to 98.53% on test queries.

[Open the comparison](https://ranked-retrieval.limingrui2.chatgpt.site/?study=recall) · [Data and method](validation/README.md) · [Recomputed results](validation/results.json)

## Does adaptive search earn its extra work on digits?

On 3,072 held-out MNIST queries, adaptive search reached 99.572% recall at the same expected distance cost as a fixed-budget mix at 99.445% (+0.128 percentage points).

Three C++ graphs indexed 16,000 digit images. Exhaustive search supplied the true tenth distance. On 1,024 calibration queries we trained a 24-to-48 expansion rule. Each match mixes two fixed budgets to equal the paired policy’s mean test work.

Distance counts omit controller and memory costs. The learned rule replays recorded search prefixes. Its expected cost match uses test work counts, with no test labels.

[Compare the results](https://ranked-retrieval.limingrui2.chatgpt.site/?replica=0.0) · [Reproduce the check](validation/replication/README.md) · [Aggregate results](validation/replication/results.json)

## Does adaptive search cut both median and tail latency?

At 99.572% recall with a warm cache, adaptive search cut the median from 9.33 to 7.38 µs, but raised the 95th percentile from 16.88 to 22.46 µs.

One Apple M4 worker timed 165,888 C++ searches in randomized order over 3,072 MNIST queries, three graphs and three passes. Each call followed a warm repeat or a 64 MiB cache sweep. We mixed measured 36- and 48-step latency distributions to match aggregate recall exactly.

The matched mix uses observed recall for comparison. A calibration-only mix is reported separately. The sweep perturbs caches without guaranteeing eviction.

[Explore all 5 comparisons](https://ranked-retrieval.limingrui2.chatgpt.site/?test=0.0) · [Run the experiment](validation/extension/README.md) · [Inspect the results](validation/extension/results.json)

Run `python3 product/validation/extension/views.py --check` from the repository root with Python 3.11+ to compare every chart with the checked results. Omit `--check` to rebuild the views.

## Checking the published response

Run `npm run verify:live` in this directory. The browser report records both the source SHA-256 and the SHA-256 received over HTTPS for every file. Local checks always require exact bytes. The hosting service can add a script immediately before the final closing body tag of a live HTML page. The checker verifies both surrounding byte ranges and pins the 1,114-byte script template, allowing only its request identifier and timestamp to vary. A changed template, a shifted insertion or any other difference fails verification.
