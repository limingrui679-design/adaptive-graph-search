"""Replay each adaptive stopping depth and continue on the same graph to 192 expansions."""

import argparse
import csv
import gzip
from pathlib import Path

from tools.benchmark import NativeGraph, Truth, matrix

# isort: split
import numpy as np

from .stopping_cost import ARCHIVE, OBS, read_rows


def run(data, destination):
    adaptive = [read_rows(OBS / f"adaptive-192-{gap}.csv.gz") for gap in ("0", "0.16")]
    ids = sorted(adaptive[0])
    test = [int(v) for v in (data / "test.ids").read_text().split()]
    if len(ids) != 8000 or ids != sorted(test) or ids != sorted(adaptive[1]):
        raise ValueError("held-out IDs differ from the released cohort")
    graph = NativeGraph(data, matrix(data / "queries.u8"))
    fixed = {
        m: graph.bind({"family": "fixed", "budget": m, "gap": 0}) for m in (24, 48, 96, 192)
    }
    found = np.empty((len(ids), 10), dtype=np.int64)
    work = []
    try:
        for i, qid in enumerate(ids):
            # Replay the adaptive prefix independently before attributing differences to stopping.
            for run in adaptive:
                row = run[qid]
                depth = int(row["expansions"])
                hits, _, calls, expanded = fixed[depth](qid)
                if (
                    list(hits) != list(map(int, row["neighbor_ids"].split()))
                    or calls != int(row["distance_calls"])
                    or expanded != depth
                ):
                    raise ValueError(
                        f"fixed prefix differs at query {qid}, depth {depth}"
                    )
            hits, _, calls, expanded = fixed[192](qid)
            found[i] = hits
            work.append((calls, expanded))
    finally:
        graph.close()
    radius, exact = Truth(data).score(ids, found)
    with gzip.open(destination, "xt", encoding="utf8", newline="") as dest:
        writer = csv.writer(dest, lineterminator="\n")
        writer.writerow(
            (
                "query_id",
                "radius_hits",
                "id_hits",
                "distance_calls",
                "expansions",
                "neighbor_ids",
            )
        )
        for i, qid in enumerate(ids):
            writer.writerow(
                (qid, radius[i], exact[i], *work[i], " ".join(map(str, found[i])))
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument(
        "destination",
        type=Path,
        help=f"fresh .csv.gz output, same schema as {ARCHIVE.name}",
    )
    args = parser.parse_args()
    run(args.data, args.destination)
