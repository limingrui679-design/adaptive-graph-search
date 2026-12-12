"""Recalibrate a graph continuation policy and a separate exact-ranker router."""

import argparse
import csv
import gzip
import hashlib
import json
import math
from collections import defaultdict
from itertools import product
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
REVS = {
    "exact-ranked-retrieval": "fc5858e14d7b4d34e7a9e246eb8eb3b64f0a1dd9",
    "adaptive-graph-search": "238a298b39ea8aea33d5d75d24f08afebbd79467",
}
PINS = {
    "data/queries.tsv.gz": "f7826bff95aa82d7ee4f42ae3327596eeedbd56111979e955a619a0cc0c01f0c",
    "results/per-query.csv": "d54f9a3ccf925ed503bd624cba8858300eb6535f27a2c02ccf7458fb01fd4b67",
    "results/latency-by-query.tsv": "a0f2de2e1c7ff8af0db140924f617005679ffdabf5411076100a2e9f1b4c9eac",
    "results/observations/adaptive-192-0.16.csv.gz": "7db4a601e3b36490759385b076200c92e681262753d08659419e53328f4ea93f",
    "comparisons/fixed-192-continuation.csv.gz": "faa03409107180647369c6331cf66382a77a316f3ebddec48ce034fb6b690cbe",
    "results/observations/ef-128-0.csv.gz": "165b7ea0ff8084457a27a93137f540eeee6fef93c6b5456cb484526f8464dc87",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(root, name):
    raw = (root / name).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PINS[name], name)
    if name.endswith(".gz"):
        raw = gzip.decompress(raw)
    rows = raw.decode().splitlines()
    if name.startswith("data/"):
        return csv.reader(rows, delimiter="\t")
    return csv.DictReader(rows, delimiter="\t" if ".tsv" in name else ",")


def order(ids, corpus):
    return sorted(
        ids, key=lambda i: hashlib.sha256(f"route-v1/{corpus}/{i}".encode()).digest()
    )


def papers(root):
    # Term count is known before choosing any ranker.
    terms = {i: len(set(q.split())) for i, q in read(root, "data/queries.tsv.gz")}
    costs = defaultdict(dict)
    for x in read(root, "results/latency-by-query.tsv"):
        i, m = x["query_id"], x["method"]
        require(x["repetitions"] == "12" and m not in costs[i], "timing")
        costs[i][m] = int(x["median_ns"])
    measured = set()
    for x in read(root, "results/per-query.csv"):
        if x["k"] != "10":
            continue
        i, m = x["query_id"], x["method"]
        require(
            x["ranking_matches_oracle"] == "1"
            and terms[i] == int(x["unique_terms"])
            and m in costs[i],
            "rank parity",
        )
        measured.add((i, m))
    methods = sorted(costs[next(iter(terms))])
    require(
        len(methods) == 5 and len(terms) == len(costs) == 300 and len(measured) == 1500,
        "paper count",
    )
    ids = order(terms, "SciFact")
    fit, test = ids[:150], ids[150:]
    fixed = min(methods, key=lambda m: sum(costs[i][m] for i in fit))
    # One split, at least 15 fit queries per side. Include constant rules.
    rules = [(m, 0, m) for m in methods]
    for cut in sorted({terms[i] for i in fit}):
        if 15 <= sum(terms[i] <= cut for i in fit) <= 135:
            rules.extend((a, cut, b) for a, b in product(methods, repeat=2) if a != b)

    def pick(rule, i):
        a, k, b = rule
        return a if terms[i] <= k else b

    best = min(rules, key=lambda r: sum(costs[i][pick(r, i)] for i in fit))

    def audit(keys):
        base = [costs[i][fixed] for i in keys]
        routed = [costs[i][pick(best, i)] for i in keys]
        return {
            "queries": len(keys),
            "constant_us": round(mean(base) / 1000, 4),
            "rule_us": round(mean(routed) / 1000, 4),
            "hindsight_us": round(mean(min(costs[i].values()) for i in keys) / 1000, 4),
            "slower": sum(a > b for a, b in zip(routed, base)),
            "faster": sum(a < b for a, b in zip(routed, base)),
            "constant_fastest": sum(
                costs[i][fixed] == min(costs[i].values()) for i in keys
            ),
        }

    return {
        "constant": fixed,
        "rule": list(best),
        "candidates": len(rules),
        "fit": audit(fit),
        "test": audit(test),
    }


def graph(root):
    def fetch(name):
        rows = {}
        for r in read(root, name):
            i = r["query_id"]
            ids = r["neighbor_ids"].split()
            require(
                i not in rows
                and len(ids) == len(set(ids)) == 10
                and 0 <= int(r["radius_hits"]) <= 10,
                "invalid row",
            )
            rows[i] = (
                int(r["expansions"]),
                int(r["distance_calls"]),
                int(r["radius_hits"]),
                ids,
            )
        return rows

    early = fetch("results/observations/adaptive-192-0.16.csv.gz")
    full = fetch("comparisons/fixed-192-continuation.csv.gz")
    ef = fetch("results/observations/ef-128-0.csv.gz")
    require(
        len(early) == 8000 and early.keys() == full.keys() == ef.keys(),
        "query mismatch",
    )
    for i, (depth, calls, hits, ids) in early.items():
        d, c, h, t = full[i]
        require(
            d == 192
            and c >= calls
            and h >= hits
            and (ids != t or h == hits)
            and (depth != 192 or early[i] == full[i]),
            "trajectory mismatch",
        )
    primary = split(early, full, ef, "SIFT")
    summaries = [primary] + [split(early, full, ef, f"SIFT-{j}") for j in range(1, 21)]
    stability = []
    for j, point in enumerate(primary["targets"]):
        tests = [summary["targets"][j] for summary in summaries]
        qualifying = [p for p in tests if p["calibration_feasible"]]
        scores = [p["test"]["recall_pct"] for p in qualifying]
        stability.append(
            {
                "target_pct": point["target_pct"],
                "partitions": len(summaries),
                "qualified": len(qualifying),
                "met_when_qualified": sum(p["met"] for p in qualifying),
                "test_recall_range_pct": [min(scores), max(scores)],
                "median_test_recall_pct": median(scores),
                "median_vs_uniform_pp": median(p["vs_uniform_pp"] for p in qualifying),
            }
        )
    primary["sensitivity"] = stability
    return primary


def split(early, full, ef, salt):
    ids = order(early, salt)
    train, cal, test = ids[:2000], ids[2000:4000], ids[4000:]
    # Fit nine disjoint cells using only observable features and training quantiles.
    cut = {}
    for d in [24, 48, 96]:
        group = sorted(early[i][1] for i in train if early[i][0] == d)
        cut[d] = [group[math.ceil(len(group) * q / 3) - 1] for q in [1, 2]]

    def cell(i):
        depth, calls = early[i][:2]
        return None if depth == 192 else (depth, sum(calls > x for x in cut[depth]))

    def benefit(ids):
        delta = sum(full[i][2] - early[i][2] for i in ids)
        cost = sum(full[i][1] - early[i][1] for i in ids)
        return delta, cost

    cells = []
    for key in product(cut, range(3)):
        keep = [i for i in train if cell(i) == key]
        delta, cost = benefit(keep)
        require(cost > 0 and len(keep) > 0, "empty cell")
        cells.append(
            {
                "depth": key[0],
                "tertile": key[1] + 1,
                "n": len(keep),
                "hits": delta,
                "calls": cost,
            }
        )
    cells.sort(key=lambda c: -c["hits"] / c["calls"])
    rank = {(c["depth"], c["tertile"] - 1): j for j, c in enumerate(cells)}

    def policy(keys, count):
        selected = [i for i in keys if rank.get(cell(i), 99) < count]
        gain, cost = benefit(selected)
        hits = sum(early[i][2] for i in keys) + gain
        calls = sum(early[i][1] for i in keys) + cost
        return {
            "cells": count,
            "continued": len(selected),
            "benefited": sum(full[i][2] > early[i][2] for i in selected),
            "recall_pct": round(10 * hits / len(keys), 5),
            "mean_calls": round(calls / len(keys), 4),
            "hits": hits,
            "calls": calls,
        }

    validation = [policy(cal, j) for j in range(len(cells) + 1)]
    # Freeze the smallest qualifying prefix before looking at its test outcomes.
    locked = {
        target: next((p for p in validation if p["recall_pct"] >= target), None)
        for target in [98, 98.5, 98.75, 99]
    }
    a, b = policy(test, 0), policy(test, len(cells))
    points = []
    for target, p in locked.items():
        selected = p or validation[-1]
        trial = policy(test, selected["cells"])
        fraction = (trial["calls"] - a["calls"]) / (b["calls"] - a["calls"])
        uniform = a["recall_pct"] + fraction * (b["recall_pct"] - a["recall_pct"])
        points.append(
            {
                "target_pct": target,
                "calibration_feasible": p is not None,
                "calibration": selected,
                "test": trial,
                "met": trial["recall_pct"] >= target,
                "saved_vs_full_pct": round(100 * (1 - trial["calls"] / b["calls"]), 4),
                "uniform_expected_recall_pct": round(uniform, 5),
                "vs_uniform_pp": round(trial["recall_pct"] - uniform, 5),
            }
        )
    return {
        "train_n": len(train),
        "calibration_n": len(cal),
        "test_n": len(test),
        "call_cutoffs": {str(k): v for k, v in cut.items()},
        "ranked_cells": cells,
        "adaptive": a,
        "full": b,
        "ef128": {
            "recall_pct": 10 * mean(ef[i][2] for i in test),
            "mean_calls": mean(ef[i][1] for i in test),
        },
        "targets": points,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name, check in [
        ("exact", "results/per-query.csv"),
        ("graph", "comparisons/fixed-192-continuation.csv.gz"),
    ]:
        p.add_argument(
            "--" + name,
            type=Path,
            default=next(
                (d for d in HERE.parents if (d / check).is_file()), Path.cwd()
            ),
        )
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    out = {"revisions": REVS, "papers": papers(args.exact), "graph": graph(args.graph)}
    dest = HERE / "results.json"
    if args.check:
        require(json.loads(dest.read_text()) == out, "result drift")
    else:
        dest.write_text(json.dumps(out, indent=2) + "\n")
    print(out["papers"])
    print(out["graph"]["targets"])
