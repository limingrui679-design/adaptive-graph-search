# Search asset bundle

Serve the contents of `public/` together using HTTP or HTTPS. The ES module resolves sibling assets relative to its own URL. Leave the module unbundled or preserve that URL when copying it. Expose a link to [the source notes](public/sources.txt). No service, storage, secrets or user accounts are required.

## Browser integration

```js
import {search, preload, benchmark, graph, replay} from './search.js'

const report = await search('scifact', 'sleep duration memory', 10)
const comparison = await benchmark()
const experiment = await graph()
const failure = experiment.traces.find(t => t.queryId === 8620)
const later = replay(failure, 0.24, 192)
```

`preload('scifact')` optionally warms the index. Queries use either `scifact` or `nfcorpus`. The upper bounds are 512 input characters, 64 distinct ASCII tokens and 100 results. Invalid input rejects with an English error. An unseen term remains in the report with zero document frequency. A valid query can return no results.

The module caches assets only for this page. The default backend attempts the compiled C++17 core. A JavaScript implementation provides the same ranking and work counters under a WebAssembly restriction. To explicitly test a backend, pass a fourth argument like `{engine:'wasm',timing:false}` or `{engine:'javascript'}`. Modern browsers need DecompressionStream for the two compressed indexes. Binary MIME types are optional since the loader does not use streaming compilation.

### Query report

- `query, corpus, k, documents, meanLength, engine, equivalent` identify the request and whether all five ranked lists match dense BM25 in order, document IDs and integer scores.
- `terms` holds `term, df, idf, upper`. The upper bound is the largest contribution for that term across the corpus.
- `hits` holds `id, externalId, title, excerpt, length, url, source, score, contributions`. The ID is numeric. NFCorpus also provides the original MED identifier. The link type is either an article record or a title search. The excerpt is the opening 20 words. The score sums `contributions[].score` for all distinct terms, with each term's frequency in `tf`. Divide scores and bounds by 1,000,000 for display.
- `methods` is ordered as `dense, exhaustive, wand, block_max, best_first`. Each has `id, name, us, batch, ranking, equivalent, additions, candidates, bounds, seeks, checked, skipped, trace`. The ranking contains pairs of ID and integer score. The counters respectively cover additions, scored documents, upper-bound checks, posting seeks, checked blocks and skipped blocks.
- `us` is local warm ranking time in microseconds. A null value denotes disabled timing or insufficient clock precision. The result takes the median of three batches after warming the active query. The measured run excludes the separate trace run. `benchmark().latency` after awaiting the promise contains historical native SciFact measures. Neither the browser timings nor the recorded timings predict other devices.
- Both block traces cover all blocks in visitation order, including the unvisited suffix pruned by the best-first threshold. Each event reports a zero-based `block`, inclusive `firstId, lastId`, `bound, threshold, skipped, candidates, additions`. The threshold is taken before scoring. A tie is retained. WAND records up to 256 actual skips. A `seek` record covers the range from `firstId` up to but excluding the pivot `lastId`. A `stop` record includes the final ID. WAND reports the bound of the skipped prefix.

The measured benchmark JSON preserves the two project summary CSVs as `scifact` and `nfcorpus`, plus `latency` and `sources`. The original native results cover 300 SciFact claims and 323 NFCorpus questions for each cutoff in 1, 10 and 100. The browser computes new queries against the complete document indexes.

### Graph experiment

The graph object contains all 50 calibration settings in `validation`, the 15 locked `selection` rows and the 14 distinct measured `holdout` rows. Two calibration targets share an adaptive setting. Use `family, budget, gap` as the join key. Each holdout point is evaluated on 8,000 queries. The separate `exact` object times 200 queries. The source fingerprint, measured machine and stopping cohorts are in `source, environment, stopping`.

The five `traces` illustrate the native adaptive policy with gap 0.16 and budget 192. The fields `queryId, label, expansions, calls, hits, idHits, radius, medianUs, neighbors, fixed` refer to a held-out query. The fixed-width comparator uses ef = 128. `observations` gives the same query's original per-policy measurements. Faiss uses the upstream -1 sentinel for unavailable expansions. Each entry in `steps` is an actual base-layer expansion.

- `id, parent, d2` identify a point, the expansion that discovered it and its squared distance. The root has a null parent.
- `visited` lists newly measured neighbors as pairs of ID and squared distance. Its length is `added`. `calls` includes upper-layer descent. Six final checks in `tail` explain the difference between the last expansion count and total calls.
- `best, threshold, frontier` are the best, current tenth and nearest queued squared distances. `hits` counts retained points within the official tenth-neighbor radius.
- `gap` is the relative separation of the frontier from the tenth result. `stable` tracks unchanged top-ten membership since the previous checkpoint. Both values are null outside checkpoints. The `continuation` entries record how further exploration would proceed.

`replay(trace, gap, budget)` recomputes stopping over the same recorded path and returns an updated trace. It allows a nonnegative finite gap and integer budget of 10 to 192. Historical `medianUs` is supplied only for the measured adaptive gaps 0 and 0.16 at budget 192. Other combinations return null. Query 8620 stops after 24 expansions and finds eight hits at 0.16. Raising the gap to 0.24 yields 96 expansions and all ten hits. Replay never executes a new million-vector query.

## Reproduce

Run `python3 restore.py` first. The read-only repositories will appear at `.inputs/exact-ranked-retrieval` and `.inputs/adaptive-graph-search`. Use Python 3.11+, NumPy, h5py, SciPy, curl, clang++, Node 22+ and an optional Playwright installation with Chrome. Run from this folder.

```sh
python3 -B pack.py
python3 -B verify-native.py
node verify.mjs
node verify-graph.mjs
node verify-browser.cjs
```

The static WebAssembly binary is included. To rebuild it, point WASI_SDK_PATH at a WASI SDK 25.0 directory and run `python3 -B build.py`. The program reads the upstream C++ header, removes file and token handling, adds trace hooks, and compiles the five original ranking methods with the small ABI adapter. The host computes fixed-point impacts and submits only active postings. The build used the arm64 macOS release with SHA-256 `e1e529ea226b1db0b430327809deae9246b580fa3cae32d31c82dfe770233587`.

To rebuild graph paths, run `python3 -B sift-data.py`, `python3 -B graph-paths.py` and `node verify-graph.mjs`. The first downloads and verifies the 525,128,288-byte public archive, recreates the graph from all descriptors and checks every published result. The second instruments a copy of the C++ engine. Forcing a large gap keeps the traversal going after each candidate stop. The script validates every visited distance directly, then compares adaptive, gap-only and fixed-expansion outcomes against the published per-query files.

## Verification outputs

The parity report (`.artifacts/proof.json`) covers all 9,345 ranked lists per browser backend and all six work counters against native C++. The graph proof (`.artifacts/graph-proof.json`) checks the two recorded adaptive settings and three fixed budgets for each path. The browser report (`.artifacts/browser-proof.json`) covers two isolated Chrome contexts, including one with WebAssembly disabled by content security policy. These are local checks of the assets. Site deployment and layout are separate.
