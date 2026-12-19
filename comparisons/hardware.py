"""Cross-host SIFT replay. Keep raw paired timings separate from the frozen benchmark."""

import argparse
import csv
import gzip
import hashlib
import json
import os
import platform
import random
import shlex
import subprocess
from collections import defaultdict
from contextlib import closing
from itertools import groupby
from pathlib import Path
from statistics import median

from .query_service import measurements
from .timing_report import N_QUERIES, ROOT, ROW, archived, digest_file, percentile

POLICIES = ("adaptive-192-0.16", "ef-128-0")
METHODS = ("adaptive", "ef")
INPUTS = ROOT / "comparisons/checkpoint-timing-80/run.json"
HEADER = ("pass", "query_id", "first", "adaptive_ns", "ef_ns")
SEED = 20261219
BLOCK = 80
PASSES = 8
WARM = 256
RAW = "timings.csv.gz"


def reference():
    choices = json.loads((ROOT / "results/selection.json").read_text())
    frozen = {
        f"{s['family']}-{s['budget']}-{s['gap']:g}"
        for s in choices
        if s["target"] == 0.98 and s["validation_target_met"]
    }
    if not set(POLICIES) <= frozen:
        raise ValueError("Frozen selections changed")
    records = [archived(key) for key in POLICIES]
    if records[0].keys() != records[1].keys() or len(records[0]) != N_QUERIES:
        raise ValueError("Mismatched reference queries")
    return records


def fingerprints(records):
    return {
        key: hashlib.sha256(
            b"".join(ROW.pack(*rows[q]) for q in sorted(rows))
        ).hexdigest()
        for key, rows in zip(POLICIES, records, strict=True)
    }


def schedule(ids):
    """Each shuffled sequence is repeated with both positions reversed."""
    for rep in range(PASSES):
        order = sorted(ids)
        random.Random(SEED + rep // 2).shuffle(order)
        for start in range(0, len(order), BLOCK):
            yield rep, (start // BLOCK + rep) % 2, order[start : start + BLOCK]


def read_times(path, ids):
    samples = defaultdict(list)
    with gzip.open(path, "rt", newline="") as handle:
        reader = csv.reader(handle)
        if next(reader, None) != list(HEADER):
            raise ValueError("Unexpected columns")
        for rep, first, block in schedule(ids):
            for q in block:
                row = next(reader, None)
                if (
                    not row
                    or len(row) != 5
                    or row[:3] != [str(rep), str(q), METHODS[first]]
                ):
                    raise ValueError(f"Invalid timing order at pass {rep}, query {q}")
                a, b = map(int, row[3:])
                if min(a, b) <= 0:
                    raise ValueError("Time must be positive")
                samples[q].append((first, a, b))
        if next(reader, None) is not None:
            raise ValueError("Unexpected trailing rows")
    return samples


def summarize(samples, hits):
    """Two host-specific estimands: typical query completion and each individual pass."""
    if not samples or len(hits) != 2 or any(h.keys() != samples.keys() for h in hits):
        raise ValueError("Incompatible cohorts")
    for rows in samples.values():
        if len(rows) != PASSES or any(
            sum(r[0] == i for r in rows) != PASSES // 2 for i in range(2)
        ):
            raise ValueError("Unbalanced order")
    results = {}
    deadlines = (100, 250, 500)
    sets = defaultdict(list)
    for i, method in enumerate(METHODS):

        def completed(times, limit, scores=hits[i]):
            return {q for q, t in times.items() if scores[q] >= 9 and t <= limit * 1000}

        times = {q: median(row[i + 1] for row in rows) for q, rows in samples.items()}
        for d in deadlines:
            sets[d].append(completed(times, d))
        individual = [
            len(completed({q: v[k][i + 1] for q, v in samples.items()}, 250))
            for k in range(PASSES)
        ]
        position = {}
        for slot in (0, 1):
            t = {
                q: median(row[i + 1] for row in v if row[0] == (i ^ slot))
                for q, v in samples.items()
            }
            position[("first", "second")[slot]] = len(completed(t, 250))
        results[method] = {
            "p50_us": round(median(times.values()) / 1000, 4),
            "p95_us": round(percentile(sorted(times.values()), 95) / 1000, 4),
            "per_pass_250": individual,
            "by_position_250": position,
            "radius_hits": sum(hits[i].values()),
        }
    results["queries"] = len(samples)
    results["deadlines_us"] = {
        str(d): {
            "adaptive_only": len(a - b),
            "ef_only": len(b - a),
            "both": len(a & b),
            "neither": len(samples) - len(a | b),
            "adaptive": len(a),
            "ef": len(b),
            "delta": len(a) - len(b),
        }
        for d, (a, b) in sets.items()
    }
    return results


def metadata():
    locked = json.loads(INPUTS.read_text())["input_sha256"]
    sources = json.loads((ROOT / "results/source.json").read_text())
    return {
        "inputs": locked,
        "source": sources["sha256"],
        "passes": PASSES,
        "block": BLOCK,
        "seed": SEED,
        "warmup": WARM,
        "threads": 1,
    }


def replay(folder):
    manifest = json.loads((folder / "run.json").read_text())
    records = reference()
    expected = {
        **metadata(),
        "timings_sha256": digest_file(folder / RAW),
        "outputs": fingerprints(records),
    }
    if any(manifest.get(k) != v for k, v in expected.items()):
        raise ValueError("Run provenance differs")
    if not all(
        manifest.get(k)
        for k in (
            "cpu",
            "os",
            "architecture",
            "python",
            "compiler",
            "numpy",
            "revision",
        )
    ):
        raise ValueError("Missing runtime information")
    samples = read_times(folder / RAW, records[0])
    hits = [{q: r[0] for q, r in measurements(k).items()} for k in POLICIES]
    return summarize(samples, hits)


def check(folder):
    results = replay(folder)
    if results != json.loads((folder / "summary.json").read_text()):
        raise ValueError("Timing summary differs")
    return results


def measure(data, out):
    # Import the one-thread harness before NumPy.
    from tools.benchmark import NativeGraph, matrix

    # isort: split
    import numpy as np

    from .measure_checkpoints import check_outputs, collect, cpu_description

    if out.exists():
        raise FileExistsError(out)
    spec = metadata()
    for file, digest in spec["inputs"].items():
        if digest_file(data / file) != digest:
            raise ValueError(f"Input changed: {file}")
    if json.loads((data / "source.json").read_text()) != json.loads(
        (ROOT / "results/source.json").read_text()
    ):
        raise ValueError("Source differs")
    records = reference()
    ids = set(map(int, (data / "test.ids").read_text().split()))
    dev = list(map(int, (data / "validation.ids").read_text().split()))
    if ids.intersection(dev) or ids != records[0].keys():
        raise ValueError("Split changed")
    queries = matrix(data / "queries.u8")
    base = matrix(data / "base.u8")
    radii = np.load(data / "radii.npy", allow_pickle=False)
    # Independently rescore distinct archived neighbours. Every timed call must return the same IDs.
    for name, table in zip(POLICIES, records, strict=True):
        expected_hits = measurements(name)
        for q, row in table.items():
            neighbors = row[1:11]
            if (
                len(set(neighbors)) != 10
                or min(neighbors) < 0
                or max(neighbors) >= len(base)
            ):
                raise ValueError("Invalid returned IDs")
            dx = base[list(neighbors)].astype(np.int32) - queries[q]
            if int(((dx * dx).sum(axis=1) <= radii[q]).sum()) != expected_hits[q][0]:
                raise ValueError(f"Radius mismatch in {name}, query {q}")
    out.mkdir(parents=True)
    digests = {}
    with (
        closing(NativeGraph(data, queries)) as graph,
        gzip.open(out / RAW, "wt", newline="") as stream,
    ):
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(HEADER)
        functions = (
            graph.bind({"family": "adaptive", "budget": 192, "gap": 0.16}),
            graph.bind({"family": "ef", "budget": 128, "gap": 0}),
        )
        groups = list(schedule(ids))

        for rep, blocks in groupby(groups, key=lambda v: v[0]):
            order = []
            firsts = []
            times = np.empty((2, len(ids)), dtype=np.int64)
            received = np.empty((2, len(ids), 13), dtype="<u8")
            warm = random.Random(SEED + 100 + rep // 2).sample(dev, WARM)
            for i in (1 - rep % 2, rep % 2):
                for q in warm:
                    functions[i](q)
            for _, first, block in blocks:
                span = slice(len(order), len(order) + len(block))
                for i in (first, 1 - first):
                    collect(functions[i], block, times[i, span], received[i, span])
                order.extend(block)
                firsts.extend([METHODS[first]] * len(block))
            for i, name in enumerate(POLICIES):
                expected = np.asarray([records[i][q] for q in order], dtype="<u8")
                digests[name] = check_outputs(received[i], expected, name, order)
            writer.writerows(
                (rep, q, firsts[j], times[0, j], times[1, j])
                for j, q in enumerate(order)
            )
            print("Checked both methods for pass", rep, flush=True)
    compiler = shlex.split(os.environ.get("CXX", "c++"))
    spec.update(
        cpu=cpu_description(),
        architecture=platform.machine(),
        os=platform.system() + " " + platform.release(),
        compiler=subprocess.check_output(
            [*compiler, "--version"], text=True
        ).splitlines()[0],
        numpy=np.__version__,
        python=platform.python_version(),
        timings_sha256=digest_file(out / RAW),
        outputs=digests,
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        run=os.environ.get("GITHUB_RUN_ID"),
        job_attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
    )
    (out / "run.json").write_text(json.dumps(spec, sort_keys=True, indent=2) + "\n")
    (out / "summary.json").write_text(
        json.dumps(replay(out), sort_keys=True, indent=2) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    runner = sub.add_parser("measure")
    runner.add_argument("data", type=Path)
    runner.add_argument("out", type=Path)
    audit = sub.add_parser("check")
    audit.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.command == "measure":
        measure(args.data, args.out)
    print(json.dumps(check(args.out), indent=2))
