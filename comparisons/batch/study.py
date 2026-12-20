"""Count every distance call and replay every decision without test feedback."""

import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

from .prepare import ROOT, SEEDS, SOURCES, require

HERE = Path(__file__).resolve().parent
DEST = HERE / "results"
N, CAL, WIDTH = 4096, 1024, 32
STAGES = 8
TEST = N - CAL
GROUPS = TEST // WIDTH
BUDGETS = (160, 224, 288)
METHODS = ("equal", "gap", "one_step", "transfer", "local")


def features(obs):
    near, kth, changes = (obs[..., j].astype(np.int64) for j in (1, 2, 3))
    ratio = near / np.maximum(1, kth)
    return ratio, 3 * np.searchsorted(
        [1, 1.08, 1.25], ratio, side="right"
    ) + np.searchsorted([1, 3], changes, side="right")


def fit(training, multi):
    require(training.shape == (CAL, STAGES, 6), "invalid calibration slice")
    _, cells = features(training)
    hits = training[..., 5].astype(np.int64)
    result = np.zeros((7, 12), dtype=np.int64)
    for i in range(7):
        band = cells[:, i]
        sizes = np.bincount(band, minlength=12)
        for step in range(1, (STAGES - i) if multi else 2):
            gain = hits[:, i + step] - hits[:, i]
            total = np.bincount(band, weights=gain, minlength=12).astype(np.int64)
            # Exact integer quantisation, no dependence on rounding mode.
            rate = ((total * CAL + 16 * gain.sum()) * 10**8) // (
                CAL * (sizes + 16) * step
            )
            result[i] = np.maximum(result[i], rate)
    return result


def replay(rows, table):
    # A batch has 32 independently pausable paths. Current signal only.
    count = len(rows)
    require(
        count > 0 and count % WIDTH == 0 and rows.shape == (count, STAGES, 6),
        "invalid test slice",
    )
    ratio, cell = features(rows)
    pos = np.zeros(count, dtype=np.int64)
    index = np.arange(count)
    history = []
    for step in range(1, WIDTH * 6 + 1):
        current = np.minimum(pos, 6)
        if table is not None:
            primary = table[current, cell[index, current]]
            rank = 8 * primary - current
        else:
            rank = -ratio[index, current]
        rank = rank.reshape(-1, WIDTH)
        rank[pos.reshape(-1, WIDTH) == 7] = -np.inf if table is None else -1000
        if table is None:
            highest = rank == rank.max(axis=1, keepdims=True)
            rank = np.where(highest, -pos.reshape(-1, WIDTH), -1000)
        chosen = rank.argmax(axis=1) + np.arange(count // WIDTH) * WIDTH
        pos[chosen] += 1
        if step % (2 * WIDTH) == 0:
            history.append(pos.copy())
    return np.stack(history)


def allocations(table, obs):
    equal = np.repeat(np.array([2, 4, 6])[:, None], len(obs), axis=1)
    paths = np.stack([equal, replay(obs, None), *(replay(obs, t) for t in table)])
    require(np.all(paths >= 0) and np.all(paths <= 7), "work bounds")
    require(
        np.all(
            paths.reshape(5, 3, -1, WIDTH).sum(axis=3)
            == np.array([2, 4, 6])[:, None] * WIDTH
        ),
        "batch imbalance",
    )
    return paths


def invoke(cache, corpus, seed, mode, table=None):
    folder = cache / corpus
    cmd = [
        ROOT / "build/batch",
        mode,
        folder / "base.u8",
        folder / "queries.u8",
        folder / f"{seed}.idx",
    ]
    source = None if table is None else " ".join(map(str, table.ravel()))
    p = subprocess.run(cmd, check=True, capture_output=True, text=True, input=source)
    return np.fromstring(p.stdout.strip().replace("\n", ","), sep=",", dtype=np.int64)


def verify_inputs(cache):
    records = json.loads((cache / "inputs.json").read_bytes())
    require(set(records) == set(SOURCES), "missing corpus")
    for corpus, source in SOURCES.items():
        r = records[corpus]
        require(
            (r["source"], r["train_sha256"], r["test_sha256"]) == source,
            "source mismatch",
        )
        files = {"base.u8": "base_sha256", "queries.u8": "queries_sha256"}
        files.update({f"{seed}.idx": f"index_{seed}" for seed in SEEDS})
        for name, key in files.items():
            require(
                hashlib.sha256((cache / corpus / name).read_bytes()).hexdigest()
                == r[key],
                f"input changed: {corpus}/{name}",
            )


def measure(cache, corpus, seed):
    a = invoke(cache, corpus, seed, "measure").reshape(N, STAGES, 18)
    require(
        np.all(a[..., 0] == np.arange(N)[:, None])
        and np.all(a[..., 1] == np.arange(3, 11)),
        "checkpoint order",
    )
    require(np.all((a[:, :, 8:] >= 0) & (a[:, :, 8:] < 16000)), "invalid neighbor ID")
    return a[:, :, 2:8], a[:, :, 8:]


def confirm(cache, corpus, seed, table, obs, ids, paths):
    a = invoke(cache, corpus, seed, "run", table).reshape(5, GROUPS, 3, WIDTH, 15)
    a = a.transpose(0, 2, 1, 3, 4).reshape(5, 3, TEST, 15)
    qs = np.arange(CAL, N)
    require(np.all(a[..., 0] == np.arange(5)[:, None, None]), "policy order")
    require(
        np.all(a[..., 1] == qs) and np.all(a[..., 2] == np.array([5, 7, 9])[:, None]),
        "native work rows",
    )
    require(np.array_equal(a[..., 3], paths + 3), "native schedule")
    require(np.all(a[..., 4] == obs[CAL:, 0, 0]), "shared overhead")
    require(np.array_equal(a[..., 5:], ids[qs, paths]), "native top-ten IDs")


def validate(obs):
    require(obs.shape == (N, STAGES, 6) and np.all(obs >= 0), "invalid shape")
    require(
        np.all(obs[:, :, 0] == obs[:, 0:1, 0]) and np.all(obs[:, :, 0] > 0),
        "common work",
    )
    require(
        np.all(obs[:, :, 4] == obs[:, 0:1, 4]) and np.all(obs[:, :, 2] >= obs[:, :, 4]),
        "invalid radius",
    )
    require(
        np.all(obs[:, 1:, 2] <= obs[:, :-1, 2]) and np.all(obs[:, :, 3] <= 32),
        "invalid prefix",
    )
    hits = obs[:, :, 5]
    require(
        np.all(hits <= 10) and np.all(hits[:, 1:] >= hits[:, :-1]), "invalid credit"
    )
    require(
        np.array_equal(hits == 10, obs[:, :, 2] == obs[:, :, 4]), "radius consistency"
    )


def bounds(hits, width=WIDTH, targets=(2, 4, 6)):
    """Exact multiple-choice knapsack, vectorized across batches."""
    scores = hits.reshape(-1, width, STAGES).astype(np.int32)
    dp = np.zeros((len(scores), 1), dtype=np.int32)
    for i in range(width):
        update = np.full((len(dp), dp.shape[1] + 7), -10000, np.int32)
        for k in range(STAGES):
            dest = update[:, k : k + dp.shape[1]]
            np.maximum(dest, dp + scores[:, i, k, None], out=dest)
        dp = update
    return dp[:, width * np.asarray(targets)].T


def records(obs, paths):
    x = obs[CAL:, :, 5]
    actual = x[np.arange(TEST), paths].reshape(5, 3, GROUPS, WIDTH)
    totals = actual.sum(axis=-1)
    upper = bounds(x)
    require(np.all(totals <= upper), "past the oracle")
    # Average over all permutations of each batch's exact transferred call histogram.
    transfer = paths[3].reshape(3, GROUPS, WIDTH)
    same = x.reshape(GROUPS, WIDTH, STAGES).sum(axis=1)
    perm = same[np.arange(GROUPS)[None, :, None], transfer].mean(axis=2)
    require(np.all(perm <= upper), "invalid permutation control")
    return actual, perm, upper, obs[CAL:, 0, 0].reshape(GROUPS, WIDTH).sum(axis=1)


def summarize(corpus, rows):
    observed, perm, upper, overhead = [np.stack(a) for a in zip(*rows, strict=True)]
    samples = np.random.default_rng(130941).integers(GROUPS, size=(4096, GROUPS))
    for j, budget in enumerate(BUDGETS):
        hits = observed[:, :, j, :, :].astype(np.int64)
        pct = 10 / (len(SEEDS) * WIDTH)
        denom = len(SEEDS) * TEST * 10
        means = hits.sum(axis=(0, 2, 3))
        totals = dict(zip(METHODS, map(int, means), strict=True))
        totals["permuted"] = float(perm[:, j].sum())
        totals["upper_bound"] = int(upper[:, j].sum())

        def paired(a, b, hits=hits, pct=pct):
            changes = hits[:, a] - hits[:, b]
            sums = changes.sum(axis=(0, 2))
            ci = np.quantile(sums[samples].mean(axis=1) * pct, [0.025, 0.975])
            return {
                "better": int((changes > 0).sum()),
                "worse": int((changes < 0).sum()),
                "lost_at_least_three": int((changes <= -3).sum()),
                "nine_gained": int(((hits[:, a] >= 9) & (hits[:, b] < 9)).sum()),
                "nine_lost": int(((hits[:, a] < 9) & (hits[:, b] >= 9)).sum()),
                "by_seed": changes.sum(axis=(1, 2)).tolist(),
                "interval_pp": [round(float(t), 6) for t in ci],
                "batch_hit_changes": sums.tolist(),
            }

        yield {
            "comparisons": {
                "transfer_vs_equal": paired(3, 0),
                "gap_vs_equal": paired(1, 0),
                "gap_vs_transfer": paired(1, 3),
            },
            "corpus": corpus,
            "budget": budget,
            "slots": denom,
            "common_calls": int(overhead.sum()),
            "total_calls": int(overhead.sum() + len(SEEDS) * TEST * budget),
            "credits": totals,
            "nine_hits": dict(
                zip(METHODS, map(int, (hits >= 9).sum(axis=(0, 2, 3))), strict=True)
            ),
        }


def save_or_compare(folder, name, content, write):
    path = folder / name
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    require(path.read_bytes() == content, f"changed {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache",
        type=Path,
        help="verified index directory from comparisons.batch.prepare",
    )
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    require(not args.write or args.cache, "writing requires a raw rebuild")
    if args.cache:
        verify_inputs(args.cache)
        save_or_compare(
            DEST, "inputs.json", (args.cache / "inputs.json").read_bytes(), args.write
        )
    report = []
    frozen = {}
    checks = {}
    for corpus in SOURCES:
        rows = []
        for seed in SEEDS:
            file = f"{corpus}-{seed}.csv.gz"
            if args.cache:
                invoke(args.cache, corpus, seed, "test")
                obs, ids = measure(args.cache, corpus, seed)
            else:
                obs = np.loadtxt(
                    DEST / file, skiprows=1, delimiter=",", dtype=np.int64
                ).reshape(N, STAGES, 6)
            validate(obs)
            if corpus == "mnist":
                frozen[seed] = [fit(obs[:CAL], multi) for multi in (False, True)]
            table = np.stack([*frozen[seed], fit(obs[:CAL], True)])
            paths = allocations(table, obs[CAL:])
            if args.cache:
                confirm(args.cache, corpus, seed, table, obs, ids, paths)
                if args.write:
                    import io

                    csv = io.StringIO()
                    np.savetxt(
                        csv,
                        obs.reshape(-1, 6),
                        fmt="%d",
                        delimiter=",",
                        header="common_calls,nearest,kth,admissions,cutoff,credit",
                        comments="",
                    )
                    (DEST / file).write_bytes(
                        gzip.compress(csv.getvalue().encode(), mtime=0)
                    )
                archived = np.loadtxt(
                    DEST / file, skiprows=1, delimiter=",", dtype=np.int64
                )
                require(np.array_equal(archived, obs.reshape(-1, 6)), "archive differs")
            checks[file] = {
                "rows_sha256": hashlib.sha256(
                    gzip.decompress((DEST / file).read_bytes())
                ).hexdigest(),
                "allocations_sha256": hashlib.sha256(
                    paths.astype("u1").tobytes()
                ).hexdigest(),
                "priorities_sha256": hashlib.sha256(
                    table.astype("<i8").tobytes()
                ).hexdigest(),
            }
            rows.append(records(obs, paths))
            print(corpus, seed, "checked all batch decisions", flush=True)
        report.extend(summarize(corpus, rows))
    for file, value in [("scores.json", report), ("checks.json", checks)]:
        save_or_compare(
            DEST,
            file,
            (json.dumps(value, sort_keys=True, indent=2) + "\n").encode(),
            args.write,
        )


if __name__ == "__main__":
    main()
