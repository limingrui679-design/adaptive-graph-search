"""Build and evaluate the two graph implementations under the registered protocol."""

import argparse
import csv
import ctypes as ct
import gzip
import io
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from time import perf_counter, perf_counter_ns

for variable in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[variable] = "1"

import faiss
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
K = 10
TARGETS = (0.90, 0.95, 0.98)
WIDTHS = (10, 16, 24, 32, 48, 64, 96, 128, 192, 256)
GAPS = (0, 0.02, 0.05, 0.10, 0.16, 0.24, 0.36, 0.55, 0.85, 1.2)
MODES = {"ef": 0, "fixed": 1, "adaptive": 2, "gap": 3}
faiss.omp_set_num_threads(1)


def write_json(path, value):
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")
    tmp.replace(path)


def matrix(path):
    n, dim = np.fromfile(path, dtype="<u4", count=2)
    return np.memmap(path, offset=8, dtype="u1", mode="r", shape=(int(n), int(dim)))


def write_rows(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def settings():
    for family in ("ef", "fixed", "faiss"):
        for width in WIDTHS:
            yield {"family": family, "budget": width, "gap": 0.0}
    for family in ("adaptive", "gap"):
        for gap in GAPS:
            yield {"family": family, "budget": 192, "gap": gap}


def name(setting):
    return f"{setting['family']}-{setting['budget']}-{setting['gap']:g}"


def select(rows):
    selected = []
    for family in sorted({r["family"] for r in rows}):
        family_rows = [r for r in rows if r["family"] == family]
        for target in TARGETS:
            candidates = [r for r in family_rows if r["radius_recall"] >= target]
            if not candidates:
                best = max(r["radius_recall"] for r in family_rows)
                candidates = [r for r in family_rows if r["radius_recall"] == best]
            winner = min(
                candidates, key=lambda r: (r["mean_distances"], r["p95_us"], name(r))
            )
            selected.append(
                {
                    **{key: winner[key] for key in ("family", "budget", "gap")},
                    "target": target,
                    "validation_recall": winner["radius_recall"],
                    "validation_target_met": winner["radius_recall"] >= target,
                }
            )
    return selected


class NativeGraph:
    def __init__(self, root, queries, *, library=None):
        self.queries = np.ascontiguousarray(queries)
        with (root / "base.u8").open("rb") as stream:
            header = np.fromfile(stream, dtype="<u4", count=2)
        if (
            header.size != 2
            or self.queries.dtype != np.uint8
            or self.queries.ndim != 2
            or self.queries.shape[1] != int(header[1])
        ):
            raise ValueError(
                "queries must be a byte matrix matching the indexed dimension"
            )
        if library is None:
            library = ROOT / "build" / "libags.so"
        self.lib = ct.CDLL(str(library))
        ptr = ct.c_void_p
        self.lib.ags_open.argtypes = (ct.c_char_p, ct.c_char_p)
        self.lib.ags_open.restype = ptr
        self.lib.ags_close.argtypes = (ptr,)
        self.lib.ags_close.restype = None
        self.lib.ags_search.argtypes = (
            ptr,
            ptr,
            ct.c_uint,
            ct.c_int,
            ct.c_uint,
            ct.c_double,
            ct.c_uint,
            ptr,
            ptr,
            ptr,
        )
        self.lib.ags_search.restype = ct.c_int
        self.lib.ags_error.restype = ct.c_char_p
        self.handle = self.lib.ags_open(
            os.fsencode(root / "base.u8"), os.fsencode(root / "graph.bin")
        )
        if not self.handle:
            raise RuntimeError(self.lib.ags_error().decode())
        self.qptr = [
            ptr(self.queries.ctypes.data + i * self.queries.strides[0])
            for i in range(len(self.queries))
        ]
        self.result = np.empty(K, np.int64)
        self.result_ptr = ptr(self.result.ctypes.data)
        self.calls, self.expansions = ct.c_uint64(), ct.c_uint32()
        self.counter_ptrs = (ct.byref(self.calls), ct.byref(self.expansions))

    def bind(self, setting):
        mode, budget, gap = MODES[setting["family"]], setting["budget"], setting["gap"]
        search = self.lib.ags_search

        def query(qid):
            start = perf_counter_ns()
            status = search(
                self.handle,
                self.qptr[qid],
                K,
                mode,
                budget,
                gap,
                12,
                self.result_ptr,
                *self.counter_ptrs,
            )
            elapsed = perf_counter_ns() - start
            if status:
                raise RuntimeError(self.lib.ags_error().decode())
            return self.result, elapsed, self.calls.value, self.expansions.value

        return query

    def close(self):
        if self.handle:
            self.lib.ags_close(self.handle)
            self.handle = None


class FaissGraph:
    def __init__(self, index, queries, exact=False):
        self.index = index
        self.q = queries.astype("float32")
        self.qptr = [faiss.swig_ptr(row) for row in self.q]
        self.distances = np.empty((1, K), np.float32)
        self.result = np.empty(K, np.int64)
        self.outputs = (faiss.swig_ptr(self.distances), faiss.swig_ptr(self.result))
        self.exact = exact

    def bind(self, setting):
        if not self.exact:
            self.index.hnsw.efSearch = setting["budget"]
        stats = faiss.cvar.hnsw_stats

        def query(qid):
            before = 0 if self.exact else stats.ndis
            start = perf_counter_ns()
            self.index.search_c(1, self.qptr[qid], K, *self.outputs)
            elapsed = perf_counter_ns() - start
            work = self.index.ntotal if self.exact else stats.ndis - before
            if work <= 0:
                raise ValueError("Faiss reported an empty search")
            return self.result, elapsed, work, -1

        return query


class Truth:
    def __init__(self, root):
        self.base = matrix(root / "base.u8")
        self.queries = matrix(root / "queries.u8")
        self.ids = np.load(root / "truth.npy")
        self.radii = np.load(root / "radii.npy")

    def score(self, order, found):
        if np.any(found < 0) or np.any(found >= len(self.base)):
            raise ValueError("invalid neighbor ID")
        if np.any(np.diff(np.sort(found, axis=1), axis=1) == 0):
            raise ValueError("duplicate returned neighbor")
        delta = self.queries[order, None, :].astype(np.int32) - self.base[found].astype(
            np.int32
        )
        distances = np.sum(delta * delta, axis=2, dtype=np.int32)
        radius_hits = np.sum(distances <= self.radii[order, None], axis=1)
        id_hits = np.sum(
            (found[:, :, None] == self.ids[order, None, :]).any(axis=2), axis=1
        )
        return radius_hits, id_hits


def observe(query, order, warm):
    for qid in warm:
        query(qid)
    size = len(order)
    found = np.empty((size, K), dtype=np.int32)
    timing = np.empty(size, dtype=np.int64)
    work = np.empty(size, dtype=np.int64)
    expansions = np.empty(size, dtype=np.int32)
    for i, qid in enumerate(order):
        row, timing[i], work[i], expansions[i] = query(qid)
        found[i] = row
    return {"found": found, "ns": timing, "calls": work, "expansions": expansions}


def summarize(setting, obs, hits, strict, times_ns):
    us = np.median(times_ns, axis=0) / 1000
    return {
        **setting,
        "queries": len(us),
        "radius_recall": float(np.mean(hits) / K),
        "id_recall": float(np.mean(strict) / K),
        "mean_distances": float(np.mean(obs["calls"])),
        "median_us": float(np.median(us)),
        "p95_us": float(np.quantile(us, 0.95)),
        "mean_expansions": float(np.mean(obs["expansions"]))
        if np.all(obs["expansions"] >= 0)
        else None,
    }


def save_records(path, order, obs, times, hits, strict):
    with (
        path.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed,
        io.TextIOWrapper(compressed, newline="") as stream,
    ):
        writer = csv.writer(stream)
        writer.writerow(
            [
                "query_id",
                "radius_hits",
                "id_hits",
                "distance_calls",
                "expansions",
                *[f"pass_{i + 1}_ns" for i in range(len(times))],
                "neighbor_ids",
            ]
        )
        for i, qid in enumerate(order):
            writer.writerow(
                [
                    qid,
                    hits[i],
                    strict[i],
                    obs["calls"][i],
                    obs["expansions"][i],
                    *[t[i] for t in times],
                    " ".join(map(str, obs["found"][i])),
                ]
            )


def build_faiss(root):
    base = matrix(root / "base.u8")
    x = base.astype("float32")
    index = faiss.IndexHNSWFlat(base.shape[1], 16)
    index.hnsw.efConstruction = 80
    start = perf_counter()
    index.add(x)
    seconds = perf_counter() - start
    temp = root / "faiss.partial"
    faiss.write_index(index, str(temp))
    temp.replace(root / "faiss.index")
    write_json(
        root / "faiss-build.json",
        {
            "rows": index.ntotal,
            "build_seconds": seconds,
            "index_bytes_including_vectors": (root / "faiss.index").stat().st_size,
        },
    )


def exact(root, output):
    truth = Truth(root)
    flat = faiss.IndexFlatL2(truth.base.shape[1])
    flat.add(truth.base.astype("float32"))
    ref = FaissGraph(flat, truth.queries, exact=True)
    checks = np.empty(len(ref.q))
    all_hits, all_strict = [], []
    for start in range(0, len(ref.q), 128):
        end = min(start + 128, len(ref.q))
        distances, ids = flat.search(ref.q[start:end], K)
        checks[start:end] = np.abs(distances[:, -1] - truth.radii[start:end])
        h, s = truth.score(np.arange(start, end), ids)
        all_hits.extend(h)
        all_strict.extend(s)
    if max(checks) != 0 or min(all_hits) != K:
        raise ValueError(
            "Independent full-corpus exact search disagrees with publisher boundary"
        )
    order = np.loadtxt(root / "exact-latency.ids", dtype=int)
    warm = np.loadtxt(root / "validation.ids", dtype=int)[:16]
    obs = observe(ref.bind({}), order, warm)
    hits, strict = truth.score(order, obs["found"])
    out = summarize(
        {"family": "exact", "budget": len(truth.base), "gap": 0.0},
        obs,
        hits,
        strict,
        [obs["ns"]],
    )
    save_records(
        output / "observations" / "exact.csv.gz", order, obs, [obs["ns"]], hits, strict
    )
    out.update(
        {
            "all_official_queries": len(checks),
            "max_squared_radius_error": float(max(checks)),
            "all_query_id_recall": float(np.mean(all_strict) / K),
            "all_query_radius_recall": float(np.mean(all_hits) / K),
        }
    )
    write_json(output / "exact.json", out)


def evaluate(root, output, holdout):
    truth = Truth(root)
    native = NativeGraph(root, truth.queries)
    external = FaissGraph(faiss.read_index(str(root / "faiss.index")), truth.queries)
    dev = np.loadtxt(root / "validation.ids", dtype=int)
    order = np.loadtxt(root / "test.ids", dtype=int) if holdout else dev
    if holdout and len(np.intersect1d(order, dev)):
        raise ValueError("validation and holdout overlap")
    if holdout:
        chosen = json.loads((output / "selection.json").read_text())
        policies = {
            name(s): {k: s[k] for k in ("family", "budget", "gap")} for s in chosen
        }
    else:
        policies = {name(s): s for s in settings()}
    observations, timings = {}, {key: [] for key in policies}
    rng = np.random.default_rng(1731)
    for repeat in range(3 if holdout else 1):
        for key in rng.permutation(list(policies)):
            setting = policies[key]
            engine = external if setting["family"] == "faiss" else native
            obs = observe(engine.bind(setting), order, dev[:64])
            if key in observations and (
                not np.array_equal(observations[key]["found"], obs["found"])
                or not np.array_equal(observations[key]["calls"], obs["calls"])
            ):
                raise ValueError(f"Non-deterministic results or work: {key}")
            observations[key] = obs
            timings[key].append(obs["ns"])
        print(
            f"{'holdout' if holdout else 'validation'} pass {repeat + 1} completed",
            flush=True,
        )
    rows = []
    for key, setting in policies.items():
        obs = observations[key]
        hits, strict = truth.score(order, obs["found"])
        rows.append(summarize(setting, obs, hits, strict, timings[key]))
        if holdout:
            save_records(
                output / "observations" / (key + ".csv.gz"),
                order,
                obs,
                timings[key],
                hits,
                strict,
            )
    native.close()
    if holdout:
        write_rows(output / "holdout.csv", rows)
    else:
        write_rows(output / "validation.csv", rows)
        write_json(output / "selection.json", select(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage", choices=["build-faiss", "exact", "calibrate", "holdout", "manifest"]
    )
    parser.add_argument("data", type=Path)
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    output = args.results
    (output / "observations").mkdir(parents=True, exist_ok=True)
    if args.stage == "build-faiss":
        build_faiss(args.data)
    elif args.stage == "exact":
        exact(args.data, output)
    elif args.stage == "manifest":
        meta = {
            "processor": platform.processor() or platform.machine(),
            "machine": platform.machine(),
            "os": platform.platform(),
            "python": platform.python_version(),
            "numpy": np.__version__,
            "faiss": faiss.__version__,
            "faiss_build_options": str(faiss.get_compile_options()).strip(),
            "search_threads": faiss.omp_get_max_threads(),
            "M": 16,
            "ef_construction": 80,
            "custom_seed": 731,
            "compiler": subprocess.check_output(
                [os.environ.get("CXX", "c++"), "--version"], text=True
            ).splitlines()[0],
            "custom": json.loads((args.data / "build.json").read_text()),
            "faiss_graph": json.loads((args.data / "faiss-build.json").read_text()),
        }
        if sys.platform == "darwin":
            meta["processor"] = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
            ).strip()
        meta["graph_structure"] = json.loads(
            subprocess.check_output(
                [
                    str(ROOT / "build" / "ann"),
                    "inspect",
                    str(args.data / "base.u8"),
                    str(args.data / "graph.bin"),
                ],
                text=True,
            )
        )
        audit = meta["graph_structure"]
        tail = audit["exact_tail_ids"]
        ensure_corpus = matrix(args.data / "base.u8")
        probes = []
        if tail:
            queries = np.ascontiguousarray(ensure_corpus[tail])
            verification_graph = NativeGraph(args.data, queries)
            probe = verification_graph.bind({"family": "ef", "budget": 16, "gap": 0.0})
            for i, row_id in enumerate(tail):
                hits, _, calls, _ = probe(i)
                nearest_id = int(hits[0])
                difference = queries[i].astype(np.int32) - ensure_corpus[
                    nearest_id
                ].astype(np.int32)
                probes.append(
                    {
                        "row_id": row_id,
                        "returned_ids": hits.tolist(),
                        "first_squared_distance": int(difference @ difference),
                        "distance_evaluations": calls,
                    }
                )
            verification_graph.close()
        write_json(
            output / "topology.json", {"graph": audit, "direct_query_probes": probes}
        )
        meta["memory_probe"] = {
            engine: json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        str(ROOT / "tools" / "memory_probe.py"),
                        str(args.data),
                        engine,
                    ],
                    text=True,
                )
            )
            for engine in ("custom", "faiss")
        }
        write_json(output / "environment.json", meta)
    else:
        evaluate(args.data, output, args.stage == "holdout")


if __name__ == "__main__":
    main()
