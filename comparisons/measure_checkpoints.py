"""Time two pinned native implementations on the same frozen graph and query orders."""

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
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

from tools.benchmark import NativeGraph, matrix

# The benchmark sets the native thread limits before NumPy is imported.
# isort: split
import numpy as np

from .timing_report import (
    CASES,
    N_QUERIES,
    REVISIONS,
    ROOT,
    SEED,
    SHORT_BLOCK,
    WARM,
    archived,
    blocks,
    digest_file,
    measurement_order,
    query_order,
    reports,
)

FLAGS = ["-O3", "-std=c++20", "-Wall", "-Wextra", "-Wpedantic", "-fPIC", "-shared"]


def build_libraries(work, compiler):
    libs = {}
    for version, commit in REVISIONS.items():
        directory = work / version
        directory.mkdir()
        for source in ("index.hpp", "index.cpp", "interop.cpp"):
            content = subprocess.check_output(
                ["git", "show", f"{commit}:src/{source}"], cwd=ROOT
            )
            (directory / source).write_bytes(content)
        libs[version] = directory / "libags.so"
        subprocess.run(
            [*compiler, *FLAGS, "index.cpp", "interop.cpp", "-o", str(libs[version])],
            cwd=directory,
            check=True,
        )
    return libs


def warm_search(graph, case, warm):
    family, budget, gap = CASES[case]
    query = graph.bind({"family": family, "budget": budget, "gap": gap})
    for qid in warm:
        query(qid)
    return query


def collect(query, order, times, received):
    for i, qid in enumerate(order):
        neighbors, times[i], calls, expansions = query(qid)
        received[i, 0] = qid
        received[i, 1:11] = neighbors
        received[i, 11:] = calls, expansions


def check_outputs(received, expected, case, order):
    # All storage, comparisons and hashing happen outside the existing native-call timer.
    if not np.array_equal(received, expected):
        i = int(np.flatnonzero(np.any(received != expected, axis=1))[0])
        raise ValueError(
            f"Published neighbours or search work differ for {case}, query {order[i]}"
        )
    canonical = received[np.argsort(order)]
    return hashlib.sha256(canonical.tobytes()).hexdigest()


def measure_pair(graphs, case, order, warm, expected, first, block_size):
    times = {v: np.empty(len(order), dtype=np.int64) for v in REVISIONS}
    received = {v: np.empty((len(order), 13), dtype="<u8") for v in REVISIONS}
    if block_size == len(order):
        # In the original protocol each handle is warmed just before its full pass.
        for version in measurement_order(first, 0):
            search = warm_search(graphs[version], case, warm)
            collect(search, order, times[version], received[version])
    else:
        searches = {
            v: warm_search(graphs[v], case, warm) for v in measurement_order(first, 0)
        }
        for chunk, start in enumerate(range(0, len(order), block_size)):
            interval = slice(start, start + block_size)
            for version in measurement_order(first, chunk):
                collect(
                    searches[version],
                    order[interval],
                    times[version][interval],
                    received[version][interval],
                )
    return times, {
        v: check_outputs(received[v], expected, case, order) for v in REVISIONS
    }


def cpu_description():
    if sys.platform == "darwin":
        return subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
    if Path("/proc/cpuinfo").is_file():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    return platform.machine()


def measure(data, out, block_size=N_QUERIES):
    if out.exists():
        raise FileExistsError(f"Choose a new output directory: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    sources = json.loads((ROOT / "results/source.json").read_text())
    files = ("base.u8", "queries.u8", "graph.bin", "validation.ids", "test.ids")
    hashes = {name: digest_file(data / name) for name in files}
    for split in ("validation", "test"):
        if hashes[split + ".ids"] != sources["sha256_" + split + "_ids"]:
            raise ValueError(f"Unexpected {split} split")
    dev = [int(x) for x in (data / "validation.ids").read_text().split()]
    test = set(map(int, (data / "test.ids").read_text().split()))
    queries = matrix(data / "queries.u8")
    reference = {case: archived(case) for case in CASES}
    if test.intersection(dev) or any(test != set(r) for r in reference.values()):
        raise ValueError("Cohort differs from the published split")
    compiler = shlex.split(os.environ.get("CXX", "c++"))
    with (
        tempfile.TemporaryDirectory(dir=out.parent) as stage,
        tempfile.TemporaryDirectory() as build,
    ):
        folder = Path(stage) / "results"
        folder.mkdir()
        libraries = build_libraries(Path(build), compiler)
        manifest = {
            "revisions": REVISIONS,
            "block_size": block_size,
            "warmup_queries_per_arm": WARM,
            "seed": SEED,
            "input_sha256": hashes,
            "compiler": subprocess.check_output(
                [*compiler, "--version"], text=True
            ).splitlines()[0],
            "flags": FLAGS,
            "cpu": cpu_description(),
            "architecture": platform.machine(),
            "os": platform.system()
            + " "
            + (platform.mac_ver()[0] or platform.release()),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "timing_scope": "single Python-to-native query including return of ten IDs",
            "output_digests": {},
        }
        raw = folder / "queries.csv.gz"
        with gzip.open(raw, "wt", newline="") as dst:
            writer = csv.writer(dst, lineterminator="\n")
            writer.writerow(
                ("round", "case", "first", "query_id", "sort_ns", "counter_ns")
            )
            for rep, case, first in blocks():
                order = query_order(reference[case], rep, case)
                warm = random.Random(
                    SEED + 1000 * rep + list(CASES).index(case)
                ).sample(dev, WARM)
                expected = np.asarray(
                    [reference[case][qid] for qid in order], dtype="<u8"
                )
                # Allocate the two graph handles in both orders, independently of measurement order.
                allocation = list(REVISIONS)
                if (rep - 1) // 2 % 2:
                    allocation.reverse()
                with ExitStack() as stack:
                    graphs = {}
                    for version in allocation:
                        graph = NativeGraph(data, queries, library=libraries[version])
                        stack.callback(graph.close)
                        graphs[version] = graph
                    times, digests = measure_pair(
                        graphs, case, order, warm, expected, first, block_size
                    )
                manifest["output_digests"][f"{rep}/{case}"] = digests
                writer.writerows(
                    (
                        rep,
                        case,
                        measurement_order(first, i // block_size)[0],
                        qid,
                        times["sort"][i],
                        times["counter"][i],
                    )
                    for i, qid in enumerate(order)
                )
                print(f"Verified both builds for round {rep}, {case}", flush=True)
        manifest["query_times_sha256"] = digest_file(raw)
        (folder / "run.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        )
        for name, content in reports(folder).items():
            (folder / name).write_text(content)
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "data", type=Path, help="prepared SIFT1M corpus, graph and split files"
    )
    parser.add_argument(
        "out", type=Path, help="new directory for the raw and summarized timings"
    )
    parser.add_argument(
        "--block-size", type=int, choices=(N_QUERIES, SHORT_BLOCK), default=N_QUERIES
    )
    args = parser.parse_args()
    measure(args.data, args.out, args.block_size)
