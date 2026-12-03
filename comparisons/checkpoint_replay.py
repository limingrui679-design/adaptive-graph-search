"""Check optimized checkpoints against every published neighbor ID and work counter."""

import argparse
import csv
import gzip
import sys
from pathlib import Path

from tools.benchmark import NativeGraph, ROOT, matrix


def replay(cache):
    graph = NativeGraph(cache, matrix(cache / "queries.u8"))
    rows = []
    try:
        for gap in (0, 0.16):
            query = graph.bind(dict(family="adaptive", budget=192, gap=gap))
            archive = ROOT / "results" / "observations" / f"adaptive-192-{gap}.csv.gz"
            with gzip.open(archive, "rt") as stream:
                count = 0
                for record in csv.DictReader(stream):
                    qid = int(record["query_id"])
                    ids, _, calls, expansions = query(qid)
                    if list(ids) != list(map(int, record["neighbor_ids"].split())):
                        raise ValueError(f"Neighbor mismatch at query {qid}, gap {gap}")
                    if (calls, expansions) != (
                        int(record["distance_calls"]),
                        int(record["expansions"]),
                    ):
                        raise ValueError(
                            f"Search trajectory mismatch at query {qid}, gap {gap}"
                        )
                    count += 1
                if count != 8000:
                    raise ValueError(
                        f"Expected the full holdout, received {count} queries"
                    )
                rows.append((gap, count, 10 * count))
    finally:
        graph.close()
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("gap", "checked_queries", "matched_neighbor_ids"))
    writer.writerows(replay(args.cache))
