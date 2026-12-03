"""Reconstruct early-stop recall and work relative to continuation on the same query."""

import argparse
import csv
import gzip
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OBS = ROOT / "results/observations"
ARCHIVE = Path(__file__).with_name("fixed-192-continuation.csv.gz")


def read_rows(path):
    with gzip.open(path, "rt", encoding="utf8") as stream:
        rows = {}
        for row in csv.DictReader(stream):
            qid = int(row["query_id"])
            neighbors = row["neighbor_ids"].split()
            if qid in rows or len(neighbors) != 10 or len(set(neighbors)) != 10:
                raise ValueError(f"invalid query or top ten in {path}: {qid}")
            rows[qid] = row
    return rows


def compare(early, full):
    if early.keys() != full.keys():
        raise ValueError("query cohorts differ")
    groups = defaultdict(list)
    for qid, first in early.items():
        last = full[qid]
        depth = int(first["expansions"])
        gained = int(last["radius_hits"]) - int(first["radius_hits"])
        calls = int(last["distance_calls"]) - int(first["distance_calls"])
        changed = first["neighbor_ids"] != last["neighbor_ids"]
        if (
            int(last["expansions"]) != 192
            or not 0 < depth <= 192
            or gained < 0
            or calls < 0
            or (not changed and gained != 0)
            or (depth == 192 and (changed or gained or calls))
        ):
            raise ValueError(f"invalid continuation at query {qid}")
        for key in ("all", depth):
            groups[key].append((gained, calls, changed))
    for key, records in groups.items():
        hits, calls, changes = zip(*records, strict=True)
        n = len(records)
        yield (
            key,
            n,
            sum(h > 0 for h in hits),
            sum(changes),
            sum(hits),
            f"{10 * sum(hits) / n:.5f}",
            sum(calls),
            f"{sum(calls) / n:.4f}",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, default=ARCHIVE)
    full = read_rows(parser.parse_args().reference)
    if len(full) != 8000:
        raise ValueError("incomplete reference")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        (
            "adaptive_gap",
            "initial_depth",
            "queries",
            "queries_gaining_radius_hits",
            "queries_changing_ids",
            "extra_radius_hits",
            "recall_gain_pp",
            "extra_distance_calls",
            "mean_extra_calls",
        )
    )
    for gap in ("0", "0.16"):
        rows = compare(read_rows(OBS / f"adaptive-192-{gap}.csv.gz"), full)
        for row in sorted(rows, key=lambda r: 0 if r[0] == "all" else r[0]):
            writer.writerow((gap, *row))
