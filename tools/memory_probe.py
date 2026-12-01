"""Measure resident index footprint in a fresh, warmed process using identical imports."""

import argparse
import gc
import json
import os
import resource
import subprocess
import sys
from pathlib import Path

import benchmark as b
import numpy as np


def resident():
    kib = int(
        subprocess.check_output(["ps", "-o", "rss=", "-p", str(os.getpid())], text=True)
    )
    return kib * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("engine", choices=["custom", "faiss"])
    args = parser.parse_args()
    queries = b.matrix(args.data / "queries.u8")
    warm = np.loadtxt(args.data / "validation.ids", dtype=int)[:128]
    gc.collect()
    before = resident()
    if args.engine == "custom":
        index = b.NativeGraph(args.data, queries)
        fn = index.bind({"family": "ef", "budget": 64, "gap": 0.0})
    else:
        index = b.FaissGraph(
            b.faiss.read_index(str(args.data / "faiss.index")), queries
        )
        fn = index.bind({"budget": 64})
    for i in warm:
        fn(i)
    after = resident()
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(
        json.dumps(
            {
                "rss_before_bytes": before,
                "rss_after_bytes": after,
                "rss_increment_bytes": after - before,
                "process_peak_bytes": peak * (1 if sys.platform == "darwin" else 1024),
                "warm_queries": len(warm),
            }
        )
    )
    if args.engine == "custom":
        index.close()


if __name__ == "__main__":
    main()
