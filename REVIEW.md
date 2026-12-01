# Release verification

The release uses ten checks, each worth ten points in the maintainer's
engineering review. Each row names the test a reader can repeat.

| Check | Evidence and acceptance condition |
|---|---|
| Source fidelity | [Preparation](tools/prepare.py) verifies the publisher file length and multipart fingerprint. The [independent auditor](tools/verify.py) checks its SHA-256 and compares every packed descriptor with the original. |
| Reproducible evaluation | [Protocol](PROTOCOL.md) fixes the split, grids and selection before timing the holdout. Recomputing all 15 selections from the 50 calibration configurations must recover the released choices. |
| Graph construction | [Native tests](tests/test_index.cpp) compare insertions at different prefix lengths and widths against a separate scalar oracle. Loading verifies degree bounds, edge uniqueness, levels and identity of the corpus. |
| Query implementations | Fixed HNSW, fixed expansions, stable-winner stopping and gap-only stopping run on the same custom graph. The [integration test](tests/test_benchmark.py) checks the C++ binding against exact Faiss results. |
| Structural coverage | An [independent sparse traversal](tools/topology.py) reconstructs the directed hierarchy. Each row outside it is scored exactly. The [probes](results/topology.json) verify direct recovery. A sparse test graph also exercises the exhausted-frontier fallback. |
| Independent reference | Faiss builds its own HNSW and exact indexes. [Full-corpus exact retrieval](results/exact.json) must recover the published tenth-neighbor boundary for all 10,000 queries. |
| Comparable cost | Identical queries and one thread per engine. [Raw timings](results/observations/), per-query distance counts, both build times, index bytes and fresh-process memory measurements are available for audit. |
| Statistical interpretation | [Paired intervals](results/paired.csv), [query cohorts](results/cohorts.csv) and [all methods](results/REPORT.md) are included. The auditor reconstructs the matched-recall flags, point estimates and cohort denominators. |
| Portability and recovery | [Linux and macOS jobs](.github/workflows/verify.yml) build the index and run native tests with address and undefined-behaviour sanitizers. Round-trip, truncated-index and mismatched-data tests cover persistence. |
| Reproduction from a checkout | The [one-command runner](tools/reproduce.py) uses a fresh result directory, validates the original data and audits all reported neighbors. A clean checkout can also verify the published results without fetching the descriptors. |
