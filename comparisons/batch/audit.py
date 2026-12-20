"""Recompute every prefix from raw vectors and link lists with a separate Python search."""

import argparse
import struct
from bisect import insort
from heapq import heappop, heappush
from pathlib import Path

import numpy as np
from scipy.spatial.distance import cdist

from tools.topology import read_topology

from .prepare import SEEDS, SOURCES, require
from .study import DEST, STAGES, N, measure, verify_inputs


def adjacency(path):
    tail = read_topology(path)["exact_tail_ids"]
    with path.open("rb") as f:
        header = struct.Struct("<8sIIIIQQIII")
        _, _, n, m, _, _, _, entry, top, slots = header.unpack(f.read(header.size))

        def read(dtype, count):
            return np.fromfile(f, dtype, count=count).tolist()

        height, sizes, index = read("u1", n), read("u1", n), read("<u4", n)
        links = read("<u4", n * 2 * m)
        counts = read("u1", slots)
        tower = read("<u4", slots * m)
    rows = [links[i * 2 * m : i * 2 * m + sizes[i]] for i in range(n)]
    upper = {}
    for i, level in enumerate(height):
        for offset in range(level):
            slot = index[i] + offset
            upper[i, offset + 1] = tower[slot * m : slot * m + counts[slot]]
    return entry, top, rows, upper, tail


def walk(graph, dist, cutoff):
    entry, top, rows, upper, tail = graph
    work = 1 + len(tail)
    u = entry
    for level in range(top, 0, -1):
        while True:
            group = upper[u, level]
            work += len(group)
            winner = min([u, *group], key=lambda i: (dist[i], i))
            if winner == u:
                break
            u = winner
    seen = {u, *tail}
    best = sorted((dist[i], i) for i in seen)[:10]
    queue = [(dist[u], u)]
    count = edits = 0
    while queue:
        current, node = heappop(queue)
        for j, i in enumerate(rows[node]):
            if i in seen:
                continue
            seen.add(i)
            count += 1
            point = (dist[i], i)
            heappush(queue, point)
            if len(best) < 10 or point < best[-1]:
                insort(best, point)
                del best[10:]
                edits += 1
            if count % 32 == 0:
                if count >= 96:
                    nearest = queue[0][0]
                    if j + 1 < len(rows[node]):
                        nearest = min(nearest, current)
                    hits = sum(d <= cutoff for d, _ in best)
                    yield [
                        work,
                        nearest,
                        best[-1][0],
                        edits,
                        cutoff,
                        hits,
                        *[v for _, v in best],
                    ]
                edits = 0
                if count == 320:
                    return
    raise ValueError("early exhaustion")


def audit(cache):
    verify_inputs(cache)
    require(
        (DEST / "inputs.json").read_bytes() == (cache / "inputs.json").read_bytes(),
        "manifest changed",
    )
    for corpus in SOURCES:
        folder = cache / corpus

        def images(name, n, folder=folder):
            p = folder / (name + ".u8")
            require(tuple(np.fromfile(p, "<u4", count=2)) == (n, 196), "dimensions")
            return np.fromfile(p, "u1", offset=8).reshape(n, 196).astype(np.float64)

        base = images("base", 16000)
        queries = images("queries", N)
        graphs = {}
        expected = {}
        for seed in SEEDS:
            graphs[seed] = adjacency(folder / f"{seed}.idx")
            obs, answers = measure(cache, corpus, seed)
            stored = np.loadtxt(
                DEST / f"{corpus}-{seed}.csv.gz",
                delimiter=",",
                dtype=np.int64,
                skiprows=1,
            )
            require(
                np.array_equal(obs.reshape(-1, 6), stored), "published prefix mismatch"
            )
            expected[seed] = np.concatenate([obs, answers], axis=-1).tolist()
        for start in range(0, N, 32):
            # Independent squared differences, exact in float64 for these bytes.
            d = cdist(queries[start : start + 32], base, "sqeuclidean").astype(np.int32)
            radii = np.partition(d, 9, axis=1)[:, 9].tolist()
            for q, (row, radius) in enumerate(
                zip(d.tolist(), radii, strict=True), start
            ):
                for seed, graph in graphs.items():
                    observed = list(walk(graph, row, radius))
                    require(
                        observed == expected[seed][q], f"mismatch {corpus}/{seed}/{q}"
                    )
        print(
            corpus,
            N * STAGES * len(SEEDS),
            "prefixes: state, cutoff, credit and every ID verified",
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    audit(parser.parse_args().cache)
