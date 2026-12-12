"""Calibrate a continuation rule and compare expected work on a fresh descriptor family."""

import argparse
import gzip
import hashlib
import io
import json
import struct
import subprocess
import tempfile
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RAW = {
    "train-images-idx3-ubyte.gz": "440fcabf73cc546fa21475e81ea370265605f56be210a4024d2ca8f203523609",
    "t10k-images-idx3-ubyte.gz": "8d422c7b0a1c1c79245a5bcf07fe86e33eeafee792b84584aec276f5a2dbc4e6",
}
PIN = {
    "index.cpp": "f7fb458ce12474426b1ffad1aa37da14172b3dfb561098812c25ee5129eddfeb",
    "index.hpp": "6dfb40a66c69b1ba64b55e5097c616710fea92088b48bc28c4ce995f4b2aab79",
}
ARCHIVE = HERE / "mnist.csv.gz"
URL = "https://storage.googleapis.com/cvdf-datasets/mnist/"
SEEDS = (7, 37, 101)
N = 4096
CAL = 1024


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def images(cache, name, size):
    path = cache / name
    if not path.is_file():
        with urllib.request.urlopen(URL + name, timeout=60) as f:
            buf = f.read()
        require(hashlib.sha256(buf).hexdigest() == RAW[name], name)
        path.write_bytes(buf)
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == RAW[name], name)
    unpacked = gzip.decompress(data)
    n = 60000 if name.startswith("train") else 10000
    require(
        struct.unpack(">IIII", unpacked[:16]) == (2051, n, 28, 28),
        "unexpected MNIST header",
    )
    samples = np.frombuffer(unpacked, dtype=np.uint8, offset=16).reshape(
        n, 14, 2, 14, 2
    )
    chosen = np.random.default_rng(105 + n).permutation(n)[:size]
    return (samples[chosen].sum((2, 4)) // 4).astype(np.uint8).reshape(size, 196)


def record(root, cache):
    cache.mkdir(parents=True, exist_ok=True)
    train, test = [
        images(cache, name, n) for name, n in zip(RAW, (16000, N), strict=True)
    ]
    require(not (set(map(bytes, train)) & set(map(bytes, test))), "descriptor overlap")
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        folder = Path(folder)
        runner, base, query = [folder / name for name in ("runner", "base", "test")]
        for path, data in [(base, train), (query, test)]:
            path.write_bytes(struct.pack("<II", *data.shape) + data.tobytes())
        subprocess.run(
            [
                "c++",
                "-std=c++20",
                "-O3",
                "-I",
                root / "src",
                HERE / "benchmark.cpp",
                root / "src/index.cpp",
                "-o",
                runner,
            ],
            check=True,
        )
        payload = subprocess.check_output([runner, base, query])
    rows = np.loadtxt(io.BytesIO(payload), dtype=np.int64, delimiter=",")
    # NumPy reference on an independent query grid, without the C++ distance primitive.
    for q in range(0, N, 64):
        dist = np.square(train.astype(np.int32) - test[q]).sum(axis=1)
        require(np.all(rows[q::N, 2] == np.sort(dist)[9]), "exact cutoff mismatch")
    print("Raw images, overlap and 64 independent exhaustive searches verified.")
    return payload


def route(a, calibration_n):
    """Freeze a gain-per-call table and a prefix cutoff using calibration rows only."""
    train = a[:calibration_n]
    early, deep = 5, 15  # 24 and 48 expansion checkpoints
    # The distance ratio and work consumed are known by the first checkpoint.
    features = np.c_[a[:, 3] / a[:, 4], a[:, early]]
    boundaries = np.quantile(features[:calibration_n], [0.25, 0.5, 0.75], axis=0)
    bands = (features[None] > boundaries[:, None]).sum(axis=0)
    cells = bands[:, 0] * 4 + bands[:, 1]
    gains = train[:, deep + 1] - train[:, early + 1]
    calls = train[:, deep] - train[:, early]
    cell_gains = np.bincount(cells[:calibration_n], weights=gains, minlength=16)
    cell_calls = np.bincount(cells[:calibration_n], weights=calls, minlength=16)
    rate = (cell_gains + 32 * gains.mean()) / (cell_calls + 32 * calls.mean())
    selected = []
    hits = int(train[:, early + 1].sum())
    for cell in np.argsort(-rate, kind="stable"):
        if hits / (10 * calibration_n) >= 0.995:
            break
        selected.append(int(cell))
        hits += int(cell_gains[cell])
    use_deep = np.isin(cells, selected)
    routed = np.where(use_deep[:, None], a[:, deep : deep + 2], a[:, early : early + 2])
    return routed, {
        "cells": selected,
        "calibration_recall_pct": round(10 * hits / calibration_n, 5),
        "test_continuations": int(sum(use_deep[calibration_n:])),
        "test_improved": int(
            np.count_nonzero(
                use_deep[calibration_n:]
                & (a[calibration_n:, deep + 1] > a[calibration_n:, early + 1])
            )
        ),
    }


def weighted_comparison(metrics, names, policy):
    """Interpolate fixed schedules to match average held-out distance calls in expectation."""
    j = names.index(policy)
    costs = metrics[:, :, :8, 0].mean(axis=(0, 1))
    target = metrics[:, :, j, 0].mean()
    hi = int(np.searchsorted(costs, target))
    require(0 < hi < len(costs), "target outside matched budgets")
    lo = hi - 1

    def compare(means):
        c = means[..., j, :]
        adjacent = np.sum(means[..., :8, 0] < c[..., None, 0], axis=-1)
        require(
            np.all((adjacent > 0) & (adjacent < 8)),
            "work beyond observed fixed budgets",
        )
        a = np.take_along_axis(means, (adjacent - 1)[..., None, None], axis=-2).squeeze(
            -2
        )
        b = np.take_along_axis(means, adjacent[..., None, None], axis=-2).squeeze(-2)
        weight = (c[..., 0] - a[..., 0]) / (b[..., 0] - a[..., 0])
        require(np.all((weight >= 0) & (weight <= 1)), "unstable match bracket")
        matched = a + weight[..., None] * (b - a)
        require(np.allclose(matched[..., 0], c[..., 0]), "work mismatch")
        return weight, (c[..., 1] - matched[..., 1]) * 10

    w, delta = compare(metrics.mean(axis=(0, 1)))
    # Same query appears on all three graphs. Resample query IDs, never graph/query pairs.
    by_query = metrics.mean(axis=0)
    rng = np.random.default_rng(417)
    samples = []
    for _ in range(64):
        ids = rng.integers(len(by_query), size=(64, len(by_query)))
        samples.extend(compare(by_query[ids].mean(axis=1))[1])
    ci = np.quantile(samples, [0.025, 0.975])
    per_seed = compare(metrics.mean(axis=1))[1]
    expected = (1 - w) * metrics[:, :, lo, :] + w * metrics[:, :, hi, :]
    return expected, {
        "bracket": [names[lo], names[hi]],
        "high_probability": round(float(w), 6),
        "advantage_pp": round(float(delta), 6),
        "paired_query_bootstrap_95_pp": np.round(ci, 6).tolist(),
        "per_seed_advantage_pp": np.round(per_seed, 6).tolist(),
    }


def report(data):
    obs = np.loadtxt(io.BytesIO(data), dtype=np.int64, delimiter=",").reshape(
        len(SEEDS), N, 23
    )
    require(
        np.array_equal(obs[:, 0, 0], SEEDS) and np.all(obs[:, :, 0] == obs[:, :1, 0]),
        "incorrect graph seeds",
    )
    require(
        np.all(obs[:, :, 1] == np.arange(N)) and np.all(obs[:, :, 2] == obs[0, :, 2]),
        "query matching or exact reference changed",
    )
    require(
        np.all((obs[:, :, 3] <= obs[:, :, 4]) & (obs[:, :, 4] >= obs[:, :, 2]))
        and np.all((obs[:, :, 4] == obs[:, :, 2]) == (obs[:, :, 6] == 10)),
        "bad cutoff",
    )
    matrix = obs[:, :, 5:].reshape(len(SEEDS), N, 9, 2)
    require(np.all(np.diff(matrix[:, :, :8], axis=2) >= 0), "prefix inconsistency")
    require(
        np.all((matrix[..., 1] >= 0) & (matrix[..., 1] <= 10))
        and np.all(matrix[..., 0] >= 10),
        "invalid search telemetry",
    )
    require(
        np.any(
            np.all(matrix[:, :, [0, 5, 7]] == matrix[:, :, 8:9], axis=3), axis=2
        ).all(),
        "adaptive work differs from the corresponding full prefix",
    )
    routed, rules = zip(*(route(a, CAL) for a in obs), strict=True)
    metrics = np.concatenate([matrix, np.stack(routed)[:, :, None]], axis=2)[:, CAL:]
    names = [f"Fixed {n}" for n in (24, 32, 34, 35, 36, 48, 64, 96)] + [
        "Adaptive",
        "Learned replay",
    ]
    paired = {}
    output = {}
    for name in names[-2:]:
        expected, match = weighted_comparison(metrics, names, name)
        paired[name] = match
        output[name + " match"] = expected

    output.update({name: metrics[:, :, i, :] for i, name in enumerate(names)})

    def score(name):
        calls, hits = output[name].mean(axis=(0, 1))
        return [
            name,
            round(float(10 * hits), 6),
            f"{calls:.2f} mean distance calls per query",
        ]

    rows = [
        score(n)
        for n in (
            "Fixed 24",
            "Fixed 35",
            "Adaptive match",
            "Adaptive",
            "Learned replay match",
            "Learned replay",
            "Fixed 48",
            "Fixed 96",
        )
    ]
    diff = paired["Adaptive"]["advantage_pp"]
    return {
        "title": "Does adaptive search earn its extra work on digits?",
        "answer": f"On 3,072 held-out MNIST queries, adaptive search reached {rows[3][1]:.3f}% "
        f"recall at the same expected distance cost as a fixed-budget mix at "
        f"{rows[2][1]:.3f}% ({diff:+.3f} percentage points).",
        "metric": "Mean tie-aware recall at 10 (%)",
        "unit": "%",
        "digits": 3,
        "rows": rows,
        "method": "Three C++ graphs indexed 16,000 digit images. Exhaustive search supplied the true "
        "tenth distance. On 1,024 calibration queries we trained a 24-to-48 expansion rule. "
        "Each match mixes two fixed budgets to equal the paired policy’s mean test work.",
        "boundary": "Distance counts omit controller and memory costs. The learned rule replays recorded "
        "search prefixes. Its expected cost match uses test work counts, with no test labels.",
        "source": "MNIST handwritten digits · Google CVDF mirror",
        "sourceUrl": "https://github.com/cvdfoundation/mnist",
        "details": {
            "source_sha256": RAW,
            "index_sha256": PIN,
            "seed_order": list(SEEDS),
            "rows_sha256": hashlib.sha256(data).hexdigest(),
            "calibration": list(rules),
            "matched": paired,
            "summary": [score(n) for n in output],
            "incomplete_top_tens": {
                n: int((output[n][:, :, 1] < 10).sum()) for n in names
            },
        },
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--cache", type=Path)
    p.add_argument("--check", action="store_true")
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    if args.record and not args.cache:
        p.error("--record requires --cache")
    for source, sha in PIN.items():
        require(
            hashlib.sha256((args.root / "src" / source).read_bytes()).hexdigest()
            == sha,
            f"review changed graph source: {source}",
        )
    data = (
        record(args.root.resolve(), args.cache.resolve())
        if args.record
        else gzip.decompress(ARCHIVE.read_bytes())
    )
    out = report(data)
    path = HERE / "results.json"
    if args.check:
        require(out == json.loads(path.read_text()), "published statistics differ")
    else:
        if args.record:
            ARCHIVE.write_bytes(gzip.compress(data, mtime=0))
        path.write_text(
            json.dumps(out, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        )
    print(out["answer"])


if __name__ == "__main__":
    main()
