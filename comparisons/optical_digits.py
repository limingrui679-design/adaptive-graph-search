"""Rebuild four frozen policies and score all Optdigits queries against exhaustive retrieval."""

import argparse
import csv
import gzip
import hashlib
import io
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "comparisons/optdigits"
POLICIES = (
    ("ef", 128, 0),
    ("adaptive", 192, 0),
    ("adaptive", 192, 0.16),
    ("fixed", 192, 0),
)
SPLITS = {
    "train": (3823, "e1b683cc211604fe8fd8c4417e6a69f31380e0c61d4af22e93cc21e9257ffedd"),
    "test": (1797, "6ebb3d2fee246a4e99363262ddf8a00a3c41bee6014c373ed9d9216ba7f651b8"),
}


def prepare(split, target):
    rows, fingerprint = SPLITS[split]
    source = gzip.decompress((DATA / f"{split}.csv.gz").read_bytes())
    if hashlib.sha256(source).hexdigest() != fingerprint:
        raise ValueError(f"unexpected UCI {split} split")
    table = np.loadtxt(io.BytesIO(source), delimiter=",", dtype=np.int32)
    vectors = table[:, :-1]
    if table.shape != (rows, 65) or vectors.min() < 0 or vectors.max() > 16:
        raise ValueError("invalid source dimensions or values")
    target.write_bytes(struct.pack("<II", rows, 64) + vectors.astype("u1").tobytes())
    return vectors


def measure(folder):
    train_path, test_path = folder / "base", folder / "test"
    train, test = prepare("train", train_path), prepare("test", test_path)
    ids = folder / "query.ids"
    ids.write_text("".join(f"{i}\n" for i in range(len(test))))
    binary, index = ROOT / "build/ann", folder / "graph"
    subprocess.run(
        [binary, "build", train_path, index, "16", "80", "731"],
        stdout=subprocess.DEVNULL,
        check=True,
    )
    references = []
    for q in test:
        distances = np.square(train - q).sum(axis=1)
        nearest = np.argsort(distances, kind="stable")[:10]
        references.append((set(nearest), distances[nearest[-1]]))
    results, summaries = [], []
    for mode, budget, gap in POLICIES:
        output = subprocess.check_output(
            [
                binary,
                "query",
                train_path,
                index,
                test_path,
                ids,
                "10",
                mode,
                str(budget),
                str(gap),
            ],
            text=True,
        )
        name = f"{mode}-{budget}-{gap}"
        scores, id_scores, work = [], [], []
        for i, (found, (exact, radius)) in enumerate(
            zip(csv.DictReader(io.StringIO(output)), references, strict=True)
        ):
            neighbours = np.array([int(x) for x in found["neighbor_ids"].split()])
            if (
                int(found["query_id"]) != i
                or len(set(neighbours)) != 10
                or len(neighbours) != 10
                or min(neighbours) < 0
                or max(neighbours) >= len(train)
            ):
                raise ValueError(f"invalid returned IDs at {name}, query {i}")
            distances = np.square(train[neighbours] - test[i]).sum(axis=1)
            ranked = list(zip(distances, neighbours, strict=True))
            if ranked != sorted(ranked):
                raise ValueError(f"unordered neighbours at {name}, query {i}")
            radius_hits = int(np.count_nonzero(distances <= radius))
            id_hits = len(exact.intersection(neighbours))
            calls = int(found["distance_calls"])
            results.append(
                (
                    name,
                    i,
                    found["neighbor_ids"],
                    radius_hits,
                    id_hits,
                    calls,
                    found["expansions"],
                )
            )
            scores.append(radius_hits)
            id_scores.append(id_hits)
            work.append(calls)
        denom = 10 * len(test)
        summaries.append(
            (
                name,
                len(test),
                sum(scores),
                sum(id_scores),
                denom,
                f"{sum(scores) / denom:.8f}",
                f"{sum(id_scores) / denom:.8f}",
                sum(x < 10 for x in scores),
                sum(work),
                f"{sum(work) / len(test):.4f}",
            )
        )
    return results, summaries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--observations", type=Path, help="write per-query results to a new gzip CSV"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        results, summaries = measure(Path(temp))
    if args.observations:
        with gzip.open(args.observations, "xt", newline="") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(
                (
                    "policy",
                    "query_id",
                    "neighbor_ids",
                    "radius_hits",
                    "id_hits",
                    "distance_calls",
                    "expansions",
                )
            )
            writer.writerows(results)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        (
            "policy",
            "queries",
            "radius_hits",
            "id_hits",
            "possible_hits",
            "radius_recall",
            "id_recall",
            "queries_below_full_radius_recall",
            "total_distance_calls",
            "mean_distance_calls",
        )
    )
    writer.writerows(summaries)
