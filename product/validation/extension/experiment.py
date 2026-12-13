"""Audit query latency at matched recall on one worker."""

import argparse
import gzip
import hashlib
import importlib.util
import io
import json
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "latency.csv.gz"
PINS = {
    "src/index.cpp": "f7fb458ce12474426b1ffad1aa37da14172b3dfb561098812c25ee5129eddfeb",
    "src/index.hpp": "6dfb40a66c69b1ba64b55e5097c616710fea92088b48bc28c4ce995f4b2aab79",
    "product/validation/replication/experiment.py": "eaa238c430d51f9d41399df2a53fdd5718e543059264ece8b5762ccc4479efce",
    "product/validation/replication/mnist.csv.gz": "5499df945c5bbfa974fad604ed9181ee22a24ac522ad44cd77123f4ad40c1f2f",
}
SEEDS = (7, 37, 101)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def reference(root):
    for name, sha in PINS.items():
        require(hashlib.sha256((root / name).read_bytes()).hexdigest() == sha, name)
    data = np.loadtxt(
        root / "product/validation/replication/mnist.csv.gz",
        dtype=np.int64,
        delimiter=",",
    )
    # Query ID, exact tenth distance, and (distance calls, qualifying hits) by policy.
    small = data[:, [0, 1, 2, 13, 14, 15, 16, 21, 22]].reshape(3, 4096, 9)
    require(
        np.all(small[:, :, 0] == np.array(SEEDS)[:, None])
        and np.all(small[:, :, 1] == np.arange(4096)),
        "query order",
    )
    return small


def record(root, cache, ref):
    helper = root / "product/validation/replication/experiment.py"
    spec = importlib.util.spec_from_file_location("source", helper)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        base, queries, expected, runner = (
            Path(folder) / name for name in ("base", "queries", "reference", "runner")
        )
        for path, key, n in zip((base, queries), m.RAW, (16000, 4096), strict=True):
            images = m.images(cache, key, n)
            path.write_bytes(struct.pack("<II", *images.shape) + images.tobytes())
        np.savetxt(expected, ref.reshape(-1, 9), fmt="%d")
        subprocess.run(
            [
                "c++",
                "-O3",
                "-std=c++20",
                "-I",
                root / "src",
                HERE / "timed.cpp",
                root / "src/index.cpp",
                "-o",
                runner,
            ],
            check=True,
        )
        return subprocess.check_output([runner, base, queries, expected])


def parse(payload):
    rows = np.loadtxt(io.BytesIO(payload), dtype=np.int64, delimiter=",")
    require(
        rows.shape == (27648, 10) and np.all(rows[:, 4:] > 0), "missing or invalid time"
    )
    order = (rows[:, 3, None] // (10 ** np.arange(5, -1, -1))) % 10
    require(np.all(np.sort(order, axis=1) == np.arange(1, 7)), "nonpermutation")
    first = np.bincount(order[:, 0], minlength=7)[1:]
    require(np.all(first > 4000), "interleaving not balanced")
    rows = rows[np.lexsort((rows[:, 2], rows[:, 1], rows[:, 0]))].reshape(
        3, 3, 3072, 10
    )
    require(
        np.all(rows[:, :, :, 0] == np.array(SEEDS)[:, None, None])
        and np.all(rows[:, :, :, 1] == np.arange(3)[None, :, None])
        and np.all(rows[:, :, :, 2] == np.arange(1024, 4096)[None, None, :]),
        "query or pass missing",
    )
    return rows[:, :, :, 4:].reshape(3, 3, 3072, 2, 3), first.tolist()


def weighted_times(data, hits):
    """Exact discrete mixture. Quantile of the pooled CDF, not an average of quantiles."""
    low, high, target = map(int, hits)
    require(low <= target <= high and low < high, "recall not bracketed")
    w = np.array([high - target, target - low], dtype=np.int64)
    values = data[:, :, :2].reshape(-1)
    weights = np.tile(w, data.shape[0] * data.shape[1])
    order = np.argsort(values)
    cumulative = np.cumsum(weights[order])
    fixed = values[order][
        np.searchsorted(cumulative, (cumulative[-1] * np.array([50, 95]) + 99) // 100)
    ]
    adaptive = np.sort(data[:, :, 2].ravel())[
        (data.shape[0] * data.shape[1] * np.array([50, 95]) + 99) // 100 - 1
    ]
    require(low * w[0] + high * w[1] == target * w.sum(), "wrong recall match")
    return np.array([fixed, adaptive]) / 1e3


def intervals(data, hit_rows):
    """Paired query bootstrap, retaining all graphs, repeated passes and timing arms."""
    rng = np.random.default_rng(7903)
    n = len(hit_rows)
    buckets = []
    for i in range(3):
        support, levels = np.unique(data[:, :, i].ravel(), return_inverse=True)
        buckets.append((support, levels.ravel()))
    grid = np.union1d(buckets[0][0], buckets[1][0])
    left, right = [np.searchsorted(buckets[i][0], grid, side="right") for i in (0, 1)]
    sample = []
    for _ in range(1024):
        weights = np.bincount(rng.integers(n, size=n), minlength=n)
        low, high, target = map(int, weights @ hit_rows)
        if not low <= target <= high or low == high:
            continue
        cdf = []
        for support, levels in buckets:
            count = np.bincount(levels, weights=np.repeat(weights, data.shape[1]))
            cdf.append((support, np.cumsum(count)))
        # Binary search over the fixed arms' shared time axis via coalesced buckets.
        total = n * data.shape[1]
        rank = (np.array([50, 95]) * total + 99) // 100
        pooled = np.r_[0, cdf[0][1]][left] * (high - target) + np.r_[0, cdf[1][1]][
            right
        ] * (target - low)
        fixed = grid[
            np.searchsorted(
                pooled, (np.array([50, 95]) * total * (high - low) + 99) // 100
            )
        ]
        adaptive = cdf[2][0][np.searchsorted(cdf[2][1], rank)]
        sample.append((adaptive - fixed) / 1e3)
    require(len(sample) >= 950, "too few bracketed resamples")
    return {
        "supported_draws": len(sample),
        "delta_us_95": np.quantile(sample, [0.025, 0.975], axis=0).T.round(4).tolist(),
    }


def report(raw, ref):
    data, first = parse(raw)
    hits = ref[:, :, [4, 6, 8]]
    cal = hits[:, :1024].sum(axis=(0, 1))
    test = hits[:, 1024:].sum(axis=(0, 1))
    w = (cal[2] - cal[0]) / (cal[1] - cal[0])
    equal = (test[2] - test[0]) / (test[1] - test[0])
    recall = np.round(10 * test / (3072 * 3), 6)
    stats = {
        "timing_sha256": hashlib.sha256(raw).hexdigest(),
        "pins": PINS,
        "first_position_counts": first,
        "seed_order": list(SEEDS),
        "calibration_hits": cal.tolist(),
        "test_hits": test.tolist(),
        "test_recall_pct": recall.tolist(),
        "test_probability_48": round(float(equal), 8),
        "calibration_probability_48": round(float(w), 8),
        "test_pct_for_frozen_mix": round(
            float(10 * ((1 - w) * test[0] + w * test[1]) / (3072 * 3)), 6
        ),
    }
    rows = []
    for j, name in enumerate(("Warm", "Swept")):
        x = data[:, :, :, j, :].transpose(2, 0, 1, 3).reshape(3072, 9, 3)
        matched = weighted_times(x, test)
        stats[name] = {
            "fixed_adaptive_us": matched.tolist(),
            "frozen_weight_us": weighted_times(x, cal).tolist(),
            "graph_passes_us": [
                weighted_times(x[:, i : i + 1], test).tolist() for i in range(9)
            ],
            **intervals(x, hits[:, 1024:].sum(axis=0)),
        }
        for m, label in enumerate(("Fixed mix", "Adaptive")):
            rows.append(
                [
                    f"{name} · {label}",
                    float(matched[m, 1]),
                    f"Median {matched[m, 0]:.3f} µs · {recall[2]:.3f}% recall · 27,648 paired trials",
                ]
            )
    warm = np.array(stats["Warm"]["fixed_adaptive_us"])
    return {
        "title": "Does adaptive search cut both median and tail latency?",
        "answer": f"At {recall[2]:.3f}% recall with a warm cache, adaptive search cut the median from "
        f"{warm[0, 0]:.2f} to {warm[1, 0]:.2f} µs, but raised the 95th percentile from "
        f"{warm[0, 1]:.2f} to {warm[1, 1]:.2f} µs.",
        "metric": "95th percentile latency (µs)",
        "unit": " µs",
        "digits": 2,
        "rows": rows,
        "method": "One Apple M4 worker timed 165,888 C++ searches in randomized order over 3,072 MNIST queries, "
        "three graphs and three passes. Each call followed a warm repeat or a 64 MiB cache sweep. "
        "We mixed measured 36- and 48-step latency distributions to match aggregate recall exactly.",
        "boundary": "The matched mix uses observed recall for comparison. A calibration-only mix is reported separately. "
        "The sweep perturbs caches without guaranteeing eviction.",
        "source": "MNIST · C++ graph queries and paired timing archive",
        "sourceUrl": "https://github.com/cvdfoundation/mnist",
        "details": stats,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--check", action="store_true")
    p.add_argument(
        "--record", type=Path, help="new timing CSV.gz outside this reference release"
    )
    p.add_argument("--cache", type=Path)
    args = p.parse_args()
    ref = reference(args.root.resolve())
    if args.record:
        if args.check or not args.cache or args.record.exists():
            p.error(
                "use a fresh --record destination plus --cache, separately from --check"
            )
        raw = record(args.root.resolve(), args.cache.resolve(), ref)
        args.record.write_bytes(gzip.compress(raw, mtime=0))
        result = report(raw, ref)
        print(
            json.dumps({k: result["details"][k] for k in ("Warm", "Swept")}, indent=2)
        )
        return
    result = report(gzip.decompress(ARCHIVE.read_bytes()), ref)
    path = HERE / "results.json"
    if args.check:
        require(json.loads(path.read_text()) == result, "timing statistics differ")
    else:
        path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
    print(result["answer"])


if __name__ == "__main__":
    main()
