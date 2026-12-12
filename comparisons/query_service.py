"""Evaluate joint relevance and latency targets on paired SIFT1M search queries."""

import argparse
import csv
import gzip
import json
from functools import lru_cache
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]


@lru_cache
def measurements(policy):
    rows = {}
    with gzip.open(ROOT / "results/observations" / f"{policy}.csv.gz", "rt") as handle:
        for row in csv.DictReader(handle):
            key = int(row["query_id"])
            if key in rows:
                raise ValueError("Duplicate query")
            hits = int(row["radius_hits"])
            times = [int(row[f"pass_{p}_ns"]) for p in (1, 2, 3)]
            if not 0 <= hits <= 10 or min(times) <= 0:
                raise ValueError("Invalid observation")
            rows[key] = (hits, int(median(times)))
    return rows


def frontier():
    choices = json.loads((ROOT / "results/selection.json").read_text())
    groups = {}
    for choice in choices:
        target = round(choice["target"] * 100)
        family = choice["family"]
        key = f"{family}-{choice['budget']}-{choice['gap']:g}"
        groups.setdefault(target, {})[family] = measurements(key)
    output = []
    for target, methods in sorted(groups.items()):
        adaptive = methods["adaptive"]
        ids = set(adaptive)
        if len(ids) != 8000 or any(set(v) != ids for v in methods.values()):
            raise ValueError("Paired queries differ")
        for family in ["fixed", "ef", "faiss"]:
            other = methods[family]
            for hits in (8, 9, 10):
                for deadline in (100, 250, 500):

                    def passes(row, minimum=hits, limit=deadline):
                        return row[0] >= minimum and row[1] <= limit * 1000

                    a = {q for q in ids if passes(adaptive[q])}
                    b = {q for q in ids if passes(other[q])}
                    output.append(
                        {
                            "target": target,
                            "baseline": family,
                            "hits": hits,
                            "deadline_us": deadline,
                            "queries": len(ids),
                            "both": len(a & b),
                            "adaptive_only": len(a - b),
                            "baseline_only": len(b - a),
                            "neither": len(ids - a - b),
                        }
                    )
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    rows = frontier()
    out = ROOT / "showcase/service.json"
    rendered = json.dumps(rows, indent=2) + "\n"
    if args.write:
        out.write_text(rendered)
    elif out.read_text() != rendered:
        raise SystemExit("Joint operating points differ")
