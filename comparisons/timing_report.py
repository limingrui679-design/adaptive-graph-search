"""Rebuild paired latency summaries and verify query cohorts against the archived searches."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import random
import struct
from itertools import groupby
from pathlib import Path
from statistics import median
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "comparisons/checkpoint-timing"
REVISIONS = {
    "sort": "89586d6d365cb9c3851646dda09bb6a41c631ae2",
    "counter": "68e35ea6bd1886b3632d001aa49599c99121d77a",
}
CASES = {
    "adaptive-192-0": ("adaptive", 192, 0.0),
    "adaptive-192-0.16": ("adaptive", 192, 0.16),
    "ef-64-0": ("ef", 64, 0.0),
}
ROUNDS = 8
SEED = 20261203
WARM = 256
N_QUERIES = 8000
SHORT_BLOCK = 80
ROW = struct.Struct("<13Q")  # ID, ten ranked neighbours, distance calls, expansions


class PairedRound(NamedTuple):
    round: int
    case: str
    first: str
    sort_p50_us: float
    counter_p50_us: float
    paired_p50_change_pct: float
    sort_p95_us: float
    counter_p95_us: float
    paired_p95_change_pct: float


def blocks():
    cases = list(CASES)
    for rep in range(1, ROUNDS + 1):
        indices = list(range(len(cases)))
        offset = (rep - 1) % len(cases)
        indices = indices[offset:] + indices[:offset]
        if (rep - 1) // len(cases) % 2:
            indices.reverse()
        for index in indices:
            first = "sort" if (rep - 1 + index) % 2 == 0 else "counter"
            yield rep, cases[index], first


def query_order(ids, rep, case):
    order = sorted(ids)
    rng = random.Random(SEED + 100 * rep + list(CASES).index(case))
    rng.shuffle(order)
    return order


def measurement_order(first, chunk):
    second = "counter" if first == "sort" else "sort"
    return (second, first) if chunk % 2 else (first, second)


def archived(case):
    with gzip.open(ROOT / "results/observations" / (case + ".csv.gz"), "rt") as src:
        records = {}
        for r in csv.DictReader(src):
            qid = int(r["query_id"])
            neighbors = list(map(int, r["neighbor_ids"].split()))
            if qid in records or len(neighbors) != 10:
                raise ValueError(f"Invalid reference row at {case}/{qid}")
            records[qid] = (
                qid,
                *neighbors,
                int(r["distance_calls"]),
                int(r["expansions"]),
            )
    if len(records) != N_QUERIES:
        raise ValueError("Incomplete held-out reference")
    return records


def digest_file(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def percentile(ordered, percent):
    low, fraction = divmod((len(ordered) - 1) * percent, 100)
    if fraction == 0:
        return ordered[low]
    return ordered[low] + (ordered[low + 1] - ordered[low]) * fraction / 100


def table(columns, rows):
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(f"{x:.4f}" if isinstance(x, float) else x for x in row)
    return output.getvalue()


def reports(folder):
    manifest = json.loads((folder / "run.json").read_text())
    source = json.loads((ROOT / "results/source.json").read_text())
    for split in ("validation", "test"):
        if (
            manifest["input_sha256"][split + ".ids"]
            != source["sha256_" + split + "_ids"]
        ):
            raise ValueError(f"Unexpected {split} split")
    block_size = manifest.get("block_size", N_QUERIES)
    if block_size not in (N_QUERIES, SHORT_BLOCK):
        raise ValueError("Unexpected crossover block size")
    raw = folder / "queries.csv.gz"
    if (
        manifest["revisions"] != REVISIONS
        or digest_file(raw) != manifest["query_times_sha256"]
    ):
        raise ValueError("Unexpected source revisions or timing file")
    references = {case: archived(case) for case in CASES}
    fingerprints = {}
    for case, rows in references.items():
        h = hashlib.sha256()
        for key in sorted(rows):
            h.update(ROW.pack(*rows[key]))
        fingerprints[case] = h.hexdigest()

    passes = []
    order_deltas = {case: {version: [] for version in REVISIONS} for case in CASES}
    with gzip.open(raw, "rt") as src:
        data = csv.DictReader(src)
        groups = groupby(data, key=lambda r: (int(r["round"]), r["case"]))
        for (key, rows), (rep, case, first) in zip(groups, blocks(), strict=True):
            if key != (rep, case):
                raise ValueError(f"Unexpected block order: {key}")
            witness = manifest["output_digests"][f"{rep}/{case}"]
            if any(witness[version] != fingerprints[case] for version in REVISIONS):
                raise ValueError(
                    f"Output fingerprint disagrees with reference at {key}"
                )
            old, new = [], []
            strata = {version: ([], []) for version in REVISIONS}
            pairs = zip(rows, query_order(references[case], rep, case), strict=True)
            for i, (row, expected) in enumerate(pairs):
                leading, _ = measurement_order(first, i // block_size)
                if int(row["query_id"]) != expected or row["first"] != leading:
                    raise ValueError(
                        f"Unexpected measurement order at {key}/{expected}"
                    )
                old.append(int(row["sort_ns"]))
                new.append(int(row["counter_ns"]))
                strata[leading][0].append(old[-1])
                strata[leading][1].append(new[-1])
            if min(old) <= 0 or min(new) <= 0:
                raise ValueError("Nonpositive query time")
            old.sort()
            new.sort()
            values = []
            for quantile in (50, 95):
                a = percentile(old, quantile) / 1000.0
                b = percentile(new, quantile) / 1000.0
                values.extend((a, b, 100.0 * (b / a - 1.0)))
            passes.append(PairedRound(rep, case, first, *values))
            for version, (old_stratum, new_stratum) in strata.items():
                if old_stratum:
                    old_tail = percentile(sorted(old_stratum), 95)
                    new_tail = percentile(sorted(new_stratum), 95)
                    order_deltas[case][version].append(
                        100.0 * (new_tail / old_tail - 1)
                    )

    summary = []
    percentiles = PairedRound._fields[3:]
    for case in CASES:
        rows = [r for r in passes if r.case == case]
        changes = [r.paired_p95_change_pct for r in rows]
        by_order = [median(order_deltas[case][version]) for version in REVISIONS]
        summary.append(
            (
                case,
                N_QUERIES,
                ROUNDS,
                *(median(getattr(r, field) for r in rows) for field in percentiles),
                min(changes),
                max(changes),
                sum(x < 0 for x in changes),
                *by_order,
            )
        )
    return {
        "rounds.csv": table(PairedRound._fields, passes),
        "summary.csv": table(
            (
                "case",
                "distinct_queries",
                "pairs",
                *percentiles,
                "min_p95_change_pct",
                "max_p95_change_pct",
                "faster_p95_pairs",
                "p95_change_sort_first_pct",
                "p95_change_counter_first_pct",
            ),
            summary,
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=PUBLISHED)
    args = parser.parse_args()
    for name, rebuilt in reports(args.folder).items():
        if (args.folder / name).read_text() != rebuilt:
            raise SystemExit(f"Published values differ in {name}")
    print(
        f"Verified {len(CASES) * ROUNDS} paired blocks and {2 * len(CASES) * ROUNDS * N_QUERIES:,} timed searches."
    )
