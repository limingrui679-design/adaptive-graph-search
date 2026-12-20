"""Freeze three digit tables, then replay the original 8,000 SIFT1M test queries."""

import argparse
import gzip
import hashlib
import io
import json
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from tools.topology import read_topology

from .audit import walk
from .prepare import ROOT, SEEDS, require
from .study import (
    BUDGETS,
    CAL,
    DEST,
    STAGES,
    WIDTH,
    allocations,
    bounds,
    fit,
    save_or_compare,
)

SIZE = 8000
COUNT = SIZE // WIDTH
NAMES = ("equal", "gap", "mnist_7", "mnist_37", "mnist_101")
GRAPH = "fcaaeff1e75720c7039148e1438502584cd794cc58e67a15f9021c21481809aa"
LOCK = ROOT / "results"
ARCHIVE = "sift.csv.gz"


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def frozen():
    result = []
    for seed in SEEDS:
        rows = np.loadtxt(
            DEST / f"mnist-{seed}.csv.gz",
            dtype=np.int64,
            skiprows=1,
            delimiter=",",
            max_rows=CAL * STAGES,
        )
        result.append(fit(rows.reshape(CAL, STAGES, 6), True))
    return np.stack(result)


class Rows:
    """Views of only the requested adjacency lists, independent of C++."""

    def __init__(self, graph):
        self.file = np.memmap(graph, dtype="u1", mode="r")
        fmt = struct.Struct("<8sIIIIQQIII")
        magic, dim, n, m, ef, seed, _, self.entry, self.top, slots = fmt.unpack_from(
            self.file
        )
        require(
            (magic, dim, n, m, ef, seed) == (b"AGSIDX01", 128, 1000000, 16, 80, 731),
            "unexpected graph",
        )
        offset = fmt.size + n

        def take(dtype, count):
            nonlocal offset
            view = np.frombuffer(self.file, dtype=dtype, count=count, offset=offset)
            offset += view.nbytes
            return view

        self.width = take("u1", n)
        self.offset = take("<u4", n)
        self.base = take("<u4", 2 * m * n).reshape(n, 2 * m)
        self.length = take("u1", slots)
        self.tower = take("<u4", slots * m).reshape(slots, m)
        require(offset == len(self.file), "layout size")

    def __getitem__(self, item):
        if isinstance(item, tuple):
            i, l = item
            index = int(self.offset[i]) + l - 1
            return self.tower[index, : self.length[index]].tolist()
        return self.base[item, : self.width[item]].tolist()


class Distance:
    def __init__(self, base, query):
        self.base = base
        self.query = query.astype(np.int32)

    def __getitem__(self, i):
        delta = self.query - self.base[i]
        return int(delta @ delta)


def reconstruct(folder, source):
    import h5py

    lock = json.loads((LOCK / "source.json").read_bytes())
    require(digest(source) == lock["sha256"], "source checksum")
    require(
        digest(folder / "test.ids") == lock["sha256_test_ids"]
        and digest(folder / "validation.ids") == lock["sha256_validation_ids"],
        "split checksum",
    )
    ids = np.loadtxt(folder / "test.ids", dtype=int)
    dev = np.loadtxt(folder / "validation.ids", dtype=int)
    require(
        np.array_equal(
            np.r_[dev, ids], np.random.default_rng(20261201).permutation(10000)
        ),
        "split",
    )
    path = folder / "graph.bin"
    require(digest(path) == GRAPH, "SIFT graph checksum")
    base = np.memmap(
        folder / "base.u8", mode="r", offset=8, dtype="u1", shape=(1000000, 128)
    )
    q = np.memmap(
        folder / "queries.u8", mode="r", offset=8, dtype="u1", shape=(10000, 128)
    )
    with h5py.File(source) as f:
        for start in range(0, len(base), 10000):
            sl = slice(start, start + 10000)
            require(np.array_equal(f["train"][sl], base[sl]), "descriptor bytes")
        require(np.array_equal(f["test"][:], q), "query bytes")
        tenth = f["neighbors"][:, 9].astype(int)
        diff = base[tenth].astype(np.int32) - q
        radii = np.sum(diff * diff, axis=1, dtype=np.int64)
        require(
            np.allclose(np.sqrt(radii), f["distances"][:, 9], rtol=1e-5, atol=1e-4),
            "SIFT radius",
        )
    require(np.array_equal(radii, np.load(folder / "radii.npy")), "packed radii")
    rows = Rows(path)
    tail = read_topology(path)["exact_tail_ids"]
    require(
        tail
        == json.loads((LOCK / "topology.json").read_bytes())["graph"]["exact_tail_ids"],
        "tail",
    )
    graph = rows.entry, rows.top, rows, rows, tail
    records = np.empty((SIZE, STAGES, 16), np.int64)
    for j, i in enumerate(ids):
        records[j] = list(walk(graph, Distance(base, q[i]), int(radii[i])))
    # The runner starts at row 1024. Only the following test rows are scheduled.
    native = q[np.r_[dev[:CAL], ids]]
    return records[:, :, :6], records[:, :, 6:], native


def check_native(cache, matrix, rules, paths, obs, ids):
    with tempfile.TemporaryDirectory() as name:
        aligned = Path(name) / "queries.u8"
        aligned.write_bytes(struct.pack("<2I", *matrix.shape) + matrix.tobytes())
        cmd = [
            ROOT / "build/batch",
            "run",
            cache / "base.u8",
            aligned,
            cache / "graph.bin",
        ]
        out = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            check=True,
            input=" ".join(map(str, rules.ravel())),
        )
    data = np.fromstring(out.stdout.strip().replace("\n", ","), dtype=np.int64, sep=",")
    a = (
        data.reshape(5, COUNT, 3, WIDTH, 15)
        .transpose(0, 2, 1, 3, 4)
        .reshape(5, 3, SIZE, 15)
    )
    require(
        np.all(a[..., 0] == np.arange(5)[:, None, None])
        and np.all(a[..., 1] == np.arange(SIZE) + CAL),
        "test query order",
    )
    require(np.all(a[..., 2] == np.array([5, 7, 9])[:, None]), "test budget order")
    require(
        np.array_equal(a[..., 3], paths + 3) and np.all(a[..., 4] == obs[:, 0, 0]),
        "C++ work or schedule",
    )
    require(
        np.array_equal(a[..., 5:], ids[np.arange(SIZE), paths]),
        "C++ neighbour mismatch",
    )


def verify_rows(rows):
    require(rows.shape == (SIZE, STAGES, 6) and np.all(rows >= 0), "SIFT dimensions")
    require(
        np.all(rows[:, :, 0] == rows[:, 0:1, 0]) and np.all(rows[:, :, 0] > 0),
        "common work",
    )
    require(
        np.all(rows[:, :, 4] == rows[:, 0:1, 4])
        and np.all(rows[:, :, 4] <= rows[:, :, 2]),
        "true radius",
    )
    require(
        np.all(np.diff(rows[:, :, 2], axis=1) <= 0) and np.all(rows[:, :, 3] <= 32),
        "prefix progress",
    )
    hits = rows[:, :, 5]
    require(np.all(hits <= 10) and np.all(np.diff(hits, axis=1) >= 0), "invalid credit")
    require(
        np.array_equal(hits == 10, rows[:, :, 2] == rows[:, :, 4]), "saturated credit"
    )


def summary(rows, paths):
    samples = np.random.default_rng(130941).integers(COUNT, size=(4096, COUNT))
    ceiling = bounds(rows[:, :, 5])
    report = []
    for j, budget in enumerate(BUDGETS):
        hits = rows[np.arange(SIZE), paths[:, j], 5]
        totals = hits.reshape(5, COUNT, WIDTH).sum(axis=2)
        require(np.all(totals <= ceiling[j]), "hindsight bound")
        delta = hits[1] - hits[0]
        interval = np.quantile(
            delta.reshape(COUNT, WIDTH).sum(axis=1)[samples].mean(axis=1) * 10 / WIDTH,
            [0.025, 0.975],
        )
        report.append(
            dict(
                budget=budget,
                slots=SIZE * 10,
                total_calls=int(rows[:, 0, 0].sum()) + SIZE * budget,
                credits=dict(zip(NAMES, map(int, hits.sum(axis=1)), strict=True)),
                upper_bound=int(ceiling[j].sum()),
                better=int((delta > 0).sum()),
                worse=int((delta < 0).sum()),
                lost_at_least_three=int((delta <= -3).sum()),
                nine_gained=int(((hits[0] < 9) & (hits[1] >= 9)).sum()),
                nine_lost=int(((hits[0] >= 9) & (hits[1] < 9)).sum()),
                gap_vs_equal_pp=[round(float(x), 6) for x in interval],
            )
        )
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path)
    p.add_argument("--source", type=Path)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    require(not args.write or args.cache, "writing requires the raw benchmark")
    require(not args.source or args.cache, "source requires --cache")
    rules = frozen()
    archive = DEST / ARCHIVE
    if args.cache:
        obs, ids, native = reconstruct(
            args.cache, args.source or args.cache / "sift-128-euclidean.hdf5"
        )
    else:
        obs = np.loadtxt(archive, dtype=np.int64, skiprows=1, delimiter=",").reshape(
            SIZE, STAGES, 6
        )
    verify_rows(obs)
    paths = allocations(rules, obs)
    if args.cache:
        check_native(args.cache, native, rules, paths, obs, ids)
    if args.write:
        f = io.StringIO()
        np.savetxt(
            f,
            obs.reshape(-1, 6),
            fmt="%d",
            delimiter=",",
            header="common_calls,nearest,kth,admissions,cutoff,credit",
            comments="",
        )
        archive.write_bytes(gzip.compress(f.getvalue().encode(), mtime=0))
    require(
        np.array_equal(
            np.loadtxt(archive, dtype=np.int64, skiprows=1, delimiter=","),
            obs.reshape(-1, 6),
        ),
        "different prefixes",
    )
    value = dict(
        graph_sha256=GRAPH,
        rows_sha256=hashlib.sha256(gzip.decompress(archive.read_bytes())).hexdigest(),
        schedules_sha256=hashlib.sha256(paths.astype("u1").tobytes()).hexdigest(),
        scores=summary(obs, paths),
    )
    save_or_compare(
        DEST,
        "sift.json",
        (json.dumps(value, sort_keys=True, indent=2) + "\n").encode(),
        args.write,
    )
    js = (
        "const scaleScores = "
        + json.dumps(value["scores"], sort_keys=True, separators=(",", ":"))
        + "\n"
    )
    save_or_compare(ROOT / "showcase", "scale-data.js", js.encode(), args.write)
    print("SIFT1M", SIZE, "queries", paths.size, "decisions checked", flush=True)


if __name__ == "__main__":
    main()
