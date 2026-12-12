"""Pair every held-out query to measure who gains neighbours and who saves work."""

import argparse
import csv
import gzip
import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


@lru_cache
def observations(policy):
    with gzip.open(RESULTS / "observations" / (policy + ".csv.gz"), "rt") as stream:
        rows = list(csv.DictReader(stream))
    indexed = {
        int(r["query_id"]): (int(r["radius_hits"]), int(r["distance_calls"]))
        for r in rows
    }
    if len(indexed) != len(rows) or len(rows) != 8000:
        raise ValueError("duplicate or missing query in " + policy)
    return indexed


def compare(first, second):
    if first.keys() != second.keys():
        raise ValueError("policies have different holdout queries")
    matrix = [[0] * 3 for _ in range(3)]
    hits_delta = work_delta = 0
    for q, (hits, work) in first.items():
        ref_hits, ref_work = second[q]
        if not (0 <= hits <= 10 and 0 <= ref_hits <= 10 and min(work, ref_work) >= 0):
            raise ValueError("out-of-range observation")
        hit_change, cost_change = hits - ref_hits, work - ref_work
        matrix[1 + (hit_change > 0) - (hit_change < 0)][
            1 + (cost_change > 0) - (cost_change < 0)
        ] += 1
        hits_delta += hit_change
        work_delta += cost_change
    return dict(
        counts=matrix,
        hits_delta=hits_delta,
        distance_delta=work_delta,
        queries=len(first),
    )


def build():
    groups = {}
    all_rows = list(csv.DictReader((RESULTS / "holdout.csv").read_text().splitlines()))
    configs = json.loads((RESULTS / "selection.json").read_text())
    for target in sorted({r["target"] for r in configs}):
        policies = {r["family"]: r for r in configs if r["target"] == target}
        outputs = {}
        for family in ("adaptive", "ef", "faiss", "fixed"):
            row = policies[family]
            key = f"{family}-{row['budget']}-{row['gap']:g}"
            (source,) = [
                r
                for r in all_rows
                if r["family"] == family
                and int(r["budget"]) == row["budget"]
                and float(r["gap"]) == row["gap"]
            ]
            outputs[family] = dict(
                policy=key,
                recall=float(source["radius_recall"]),
                distances=float(source["mean_distances"]),
                p95=float(source["p95_us"]),
            )
            if family != "adaptive":
                delta = compare(
                    observations(outputs["adaptive"]["policy"]), observations(key)
                )
                expected = (
                    (outputs["adaptive"]["recall"] - outputs[family]["recall"])
                    * 10
                    * delta["queries"]
                )
                calls = (
                    outputs["adaptive"]["distances"] - outputs[family]["distances"]
                ) * delta["queries"]
                if (
                    round(expected) != delta["hits_delta"]
                    or round(calls) != delta["distance_delta"]
                ):
                    raise ValueError(
                        "paired observations disagree with published aggregates"
                    )
                outputs[family].update(delta)
        groups[str(round(100 * target))] = outputs
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    out = ROOT / "showcase/paired.json"
    rendered = json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    if parser.parse_args().write:
        out.write_text(rendered)
    elif out.read_text() != rendered:
        raise SystemExit("paired evidence changed")
