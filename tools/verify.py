"""Recalculate the released tables from the query records; optionally verify every neighbor against SIFT."""

import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

import numpy as np


def ensure(condition, message):
    if not condition:
        raise ValueError(message)


def read_table(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def close(actual, expected, label):
    ensure(
        math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=1e-9), label
    )


def signature(row):
    return f"{row['family']}-{int(row['budget'])}-{float(row['gap']):g}"


def check_record(root, record, expected_ids, data, passes):
    code = "exact" if record["family"] == "exact" else signature(record)
    with gzip.open(root / "observations" / (code + ".csv.gz"), "rt") as stream:
        rows = list(csv.DictReader(stream))
    ids = np.array([int(r["query_id"]) for r in rows])
    ensure(np.array_equal(ids, expected_ids), code + " split or order")
    work = np.array([int(r["distance_calls"]) for r in rows])
    ensure(np.all(work > 0), code + " positive distance counts")
    depth = np.array([int(r["expansions"]) for r in rows])
    if record["family"] in ("adaptive", "gap", "fixed"):
        ensure(np.all((depth > 0) & (depth <= int(record["budget"]))), code + " cap")
    if record["family"] in ("adaptive", "gap"):
        ensure(np.all(np.isin(depth, [12, 24, 48, 96, 192])), code + " stop checkpoint")
    close(record["mean_distances"], np.mean(work), code + " mean distances")
    if record["family"] not in ("faiss", "exact"):
        close(record["mean_expansions"], np.mean(depth), code + " mean expansions")
    times = np.array(
        [[int(r[f"pass_{i + 1}_ns"]) for i in range(passes)] for r in rows]
    )
    ensure(np.all(times > 0), code + " positive timings")
    us = np.median(times, axis=1) / 1000
    close(record["median_us"], np.median(us), code + " median")
    close(record["p95_us"], np.quantile(us, 0.95), code + " p95")
    hits = np.array([int(r["radius_hits"]) for r in rows])
    strict = np.array([int(r["id_hits"]) for r in rows])
    ensure(
        np.all((strict >= 0) & (strict <= hits) & (hits <= 10)), code + " recall bounds"
    )
    close(record["radius_recall"], hits.mean() / 10, code + " radius recall")
    close(record["id_recall"], strict.mean() / 10, code + " strict recall")
    neighbors = np.array(
        [list(map(int, r["neighbor_ids"].split())) for r in rows], dtype=np.int32
    )
    ensure(
        neighbors.shape == (len(ids), 10)
        and np.all((neighbors >= 0) & (neighbors < 1_000_000)),
        code + " returned IDs",
    )
    ensure(
        np.all(np.diff(np.sort(neighbors, axis=1), axis=1) > 0), code + " duplicate IDs"
    )
    if data:
        base, q, truth, radius = data
        for start in range(0, len(ids), 256):
            section = slice(start, start + 256)
            block = neighbors[section]
            idx = ids[section]
            diff = base[block].astype(np.int32) - q[idx, None].astype(np.int32)
            squared = np.einsum("ijk,ijk->ij", diff, diff)
            ensure(
                np.all(np.diff(squared, axis=1) >= 0), code + " distances not ordered"
            )
            ensure(
                np.array_equal(
                    np.sum(squared <= radius[idx, None], axis=1), hits[section]
                ),
                code + " radius hits",
            )
            exact_ids = np.sum(
                (block[:, :, None] == truth[idx, None, :]).any(axis=2), axis=1
            )
            ensure(np.array_equal(exact_ids, strict[section]), code + " strict hits")
    return work, hits, depth, us


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("results", type=Path)
    ap.add_argument("--data", type=Path)
    args = ap.parse_args()
    root = args.results
    src = json.loads((root / "source.json").read_text())
    ensure(
        src["sha256"]
        == "dd6f0a6ed6b7ebb8934680f861a33ed01ff33991eaee4fd60914d854a0ca5984",
        "publisher SHA-256",
    )
    ensure(
        src["bytes"] == 525128288
        and src["base_vectors"] == 1_000_000
        and src["published_queries"] == 10_000,
        "source dimensions",
    )
    order = np.random.default_rng(20261201).permutation(10_000)
    dev = order[:2000]
    test = order[2000:]
    for ids, field in ((dev, "sha256_validation_ids"), (test, "sha256_test_ids")):
        close_hash = hashlib.sha256("".join(f"{i}\n" for i in ids).encode()).hexdigest()
        ensure(close_hash == src[field], "split checksum")
    data = None
    if args.data:
        base = np.memmap(
            args.data / "base.u8",
            offset=8,
            dtype="u1",
            mode="r",
            shape=(1_000_000, 128),
        )
        queries = np.memmap(
            args.data / "queries.u8",
            offset=8,
            dtype="u1",
            mode="r",
            shape=(10_000, 128),
        )
        data = (
            base,
            queries,
            np.load(args.data / "truth.npy"),
            np.load(args.data / "radii.npy"),
        )
        with (args.data / "sift-128-euclidean.hdf5").open("rb") as f:
            ensure(
                hashlib.file_digest(f, "sha256").hexdigest() == src["sha256"],
                "fresh local source digest",
            )
        import h5py

        with h5py.File(args.data / "sift-128-euclidean.hdf5", "r") as publisher:
            ensure(
                np.array_equal(queries, publisher["test"][:]),
                "independent query conversion",
            )
            ensure(
                np.array_equal(data[2], publisher["neighbors"][:, :10]),
                "publisher neighbor IDs",
            )
            ensure(
                np.allclose(
                    np.sqrt(data[3]), publisher["distances"][:, 9], rtol=1e-5, atol=1e-4
                ),
                "publisher boundary",
            )
            for i in range(0, len(base), 8192):
                ensure(
                    np.array_equal(
                        base[i : i + 8192], publisher["train"][i : i + 8192]
                    ),
                    "independent corpus conversion",
                )
    cal = read_table(root / "validation.csv")
    locked = json.loads((root / "selection.json").read_text())
    families = {"ef", "fixed", "adaptive", "gap", "faiss"}
    ensure(
        len(cal) == 50 and len({signature(r) for r in cal}) == 50,
        "complete calibration grid",
    )
    for f in families:
        choices = [r for r in cal if r["family"] == f]
        ensure(
            len(choices) == 10 and all(int(r["queries"]) == 2000 for r in choices),
            f + " validation",
        )
        expected = (
            {0, 0.02, 0.05, 0.10, 0.16, 0.24, 0.36, 0.55, 0.85, 1.2}
            if f in ("adaptive", "gap")
            else {10, 16, 24, 32, 48, 64, 96, 128, 192, 256}
        )
        actual = {
            float(r["gap"]) if f in ("adaptive", "gap") else int(r["budget"])
            for r in choices
        }
        ensure(expected == actual, f + " registered grid")
        for target in (0.9, 0.95, 0.98):
            high = [r for r in choices if float(r["radius_recall"]) >= target]
            best = max(float(r["radius_recall"]) for r in choices)
            available = high or [
                r for r in choices if float(r["radius_recall"]) == best
            ]
            chosen = min(
                available,
                key=lambda r: (
                    float(r["mean_distances"]),
                    float(r["p95_us"]),
                    signature(r),
                ),
            )
            picked = [r for r in locked if r["family"] == f and r["target"] == target]
            ensure(
                len(picked) == 1 and signature(picked[0]) == signature(chosen),
                f + " validation-only selection",
            )
            ensure(
                picked[0]["validation_target_met"] == bool(high),
                f + " eligibility flag",
            )
            close(
                picked[0]["validation_recall"],
                chosen["radius_recall"],
                f + " stored validation recall",
            )
    scores = read_table(root / "holdout.csv")
    codes = {signature(r) for r in scores}
    ensure(
        codes == {signature(r) for r in locked} and len(scores) == len(codes),
        "holdout policies",
    )
    ensure(
        {p.name for p in (root / "observations").glob("*.gz")}
        == {f"{c}.csv.gz" for c in codes | {"exact"}},
        "raw observations manifest",
    )
    records = {signature(r): check_record(root, r, test, data, 3) for r in scores}
    exact = json.loads((root / "exact.json").read_text())
    check_record(root, exact, test[:200], data, 1)
    ensure(
        exact["all_official_queries"] == 10000
        and exact["max_squared_radius_error"] == 0
        and exact["all_query_radius_recall"] == 1,
        "full exact verification",
    )
    pairs = read_table(root / "paired.csv")
    ensure(len(pairs) == 12, "registered comparisons")
    for p in pairs:
        aw, ah, _, _ = records[p["adaptive"]]
        bw, bh, _, _ = records[p["comparator"]]
        close(p["recall_difference"], np.mean(ah - bh) / 10, "paired recall")
        close(p["distance_difference"], np.mean(aw - bw), "paired distance work")
        for term in ["recall", "distance"]:
            ensure(
                float(p[term + "_lo"])
                <= float(p[term + "_difference"])
                <= float(p[term + "_hi"]),
                "95% interval",
            )
        ensure(
            (p["matched_within_0_2pp"] == "True")
            == bool(abs(np.mean(ah - bh) / 10) <= 0.002 + 1e-12),
            "matched recall qualifier",
        )
    stops = read_table(root / "stopping.csv")
    for target in (0.9, 0.95, 0.98):
        rows = [r for r in stops if float(r["target"]) == target]
        ensure(sum(int(r["queries"]) for r in rows) == 8000, "stopping denominator")
        for r in rows:
            work, hits, depth, _ = records[r["policy"]]
            mask = depth == int(r["expanded"])
            close(r["queries"], mask.sum(), "stop count")
            close(r["radius_recall"], hits[mask].mean() / 10, "stop recall")
            close(r["mean_distances"], work[mask].mean(), "stopping work")
    cohorts = read_table(root / "cohorts.csv")
    ensure(len(cohorts) == len(stops), "paired cohort count")
    for target in (0.9, 0.95, 0.98):
        choices = {s["family"]: signature(s) for s in locked if s["target"] == target}
        group = [r for r in cohorts if float(r["target"]) == target]
        adaptive = records[choices["adaptive"]]
        fixed = records[choices["ef"]]
        ensure(
            sorted(int(r["expansions"]) for r in group)
            == sorted(np.unique(adaptive[2])),
            "all stopping cohorts covered",
        )
        for r in group:
            ensure(
                (r["adaptive"], r["fixed_ef"]) == (choices["adaptive"], choices["ef"]),
                "cohort comparison policies",
            )
            mask = adaptive[2] == int(r["expansions"])
            close(r["n"], mask.sum(), "paired cohort denominator")
            close(r["share"], mask.mean(), "paired cohort share")
            for prefix, (work, hits, _, elapsed) in (
                ("adaptive", adaptive),
                ("fixed_ef", fixed),
            ):
                close(r[prefix + "_recall"], np.mean(hits[mask]) / 10, "cohort recall")
                close(r[prefix + "_distances"], np.mean(work[mask]), "cohort work")
                close(
                    r[prefix + "_median_us"], np.median(elapsed[mask]), "cohort latency"
                )
    env = json.loads((root / "environment.json").read_text())
    ensure(
        env["search_threads"] == 1
        and env["custom"]["rows"] == env["faiss_graph"]["rows"] == 1_000_000,
        "build sizes and threads",
    )
    topology = json.loads((root / "topology.json").read_text())
    graph = topology["graph"]
    tail = graph["exact_tail_ids"]
    ensure(
        graph == env["graph_structure"]
        and graph["rows"] == graph["reachable_via_layers"] + len(tail),
        "every indexed row must have a search path or be scored exactly",
    )
    ensure(
        len(tail) == len(set(tail)) and all(0 <= i < 1_000_000 for i in tail),
        "exact tail IDs",
    )
    probes = topology["direct_query_probes"]
    ensure([r["row_id"] for r in probes] == tail, "each recovered row probed")
    for r in probes:
        ensure(
            r["first_squared_distance"] == 0 and r["row_id"] in r["returned_ids"],
            "direct retrieval of excluded row",
        )
    if args.data:
        from topology import read_topology

        expected = read_topology(args.data / "graph.bin")
        ensure(
            all(graph[k] == v for k, v in expected.items()),
            "independent sparse-graph reachability",
        )
        for r in probes:
            base = data[0]
            ensure(
                np.array_equal(base[r["row_id"]], base[r["returned_ids"][0]]),
                "original vector recovery",
            )
    ensure(
        (root / "REPORT.md").is_file() and (root / "holdout-frontier.svg").is_file(),
        "human-readable outputs",
    )
    print(
        f"Verified {len(codes)} distinct holdout configurations, 15 locked choices, 12 paired comparisons, "
        "all split hashes, observations, stopping cohorts and exact benchmarks"
        + (
            " against the original source and returned vector distances."
            if data
            else "."
        )
    )


if __name__ == "__main__":
    main()
