"""Export the complete matched test set, without image vectors, to a local-first explorer."""

import argparse
import csv
import io
import json

import numpy as np

from .prepare import ROOT, SEEDS, SOURCES, require
from .study import (
    BUDGETS,
    CAL,
    DEST,
    GROUPS,
    STAGES,
    TEST,
    WIDTH,
    N,
    allocations,
    fit,
    save_or_compare,
)


def build(write):
    site = ROOT / "showcase"
    summary = json.loads((DEST / "scores.json").read_bytes())
    groups = {(s["corpus"], s["budget"]): s for s in summary}
    f = io.StringIO()
    csv_out = csv.writer(f, lineterminator="\n")
    names = sorted(summary[0]["credits"])
    csv_out.writerow(
        [
            "corpus",
            "mean_base_calls",
            "distance_calls",
            "result_slots",
            *["credits_" + k for k in names],
            "comparison",
            "gained",
            "lost",
            "newly_at_9",
            "fell_below_9",
            "lower_pp",
            "upper_pp",
        ]
    )
    for row in summary:
        row["pairs"] = []
        for k, p in row["comparisons"].items():
            csv_out.writerow(
                [
                    row["corpus"],
                    row["budget"],
                    row["total_calls"],
                    row["slots"],
                    *[row["credits"][x] for x in names],
                    k,
                    p["better"],
                    p["worse"],
                    p["nine_gained"],
                    p["nine_lost"],
                    *p["interval_pp"],
                ]
            )
    frozen = {}
    for name in SOURCES:
        for seed in SEEDS:
            x = np.loadtxt(
                DEST / f"{name}-{seed}.csv.gz",
                delimiter=",",
                dtype=np.int64,
                skiprows=1,
            ).reshape(N, STAGES, 6)
            if name == "mnist":
                frozen[seed] = [fit(x[:CAL], multi) for multi in (False, True)]
            paths = allocations([*frozen[seed], fit(x[:CAL], True)], x[CAL:])
            for j, b in enumerate(BUDGETS):
                stages = paths[[0, 1, 3], j]
                eq, gap, transfer = x[CAL:][np.arange(TEST), stages, 5]
                # Five hex digits per query: equal hits, gap work offset and hits, transfer offset and hits.
                columns = np.stack([eq, stages[1], gap, stages[2], transfer], axis=1)
                digits = "".join(format(int(v), "x") for v in columns.ravel())
                require(len(digits) == TEST * 5, "incorrect encoding")
                groups[name, b]["pairs"].append(digits)
    for row in summary:
        cols = np.array([[int(c, 16) for c in a] for a in row["pairs"]]).reshape(
            len(SEEDS), GROUPS, WIDTH, 5
        )
        for i, name in enumerate(("equal", "gap", "transfer")):
            require(
                int(cols[..., 2 * i].sum()) == row["credits"][name],
                "wrong explorer totals",
            )
        for i in (1, 3):
            require(
                np.all((3 + cols[..., i]).sum(axis=2) * 32 == row["budget"] * WIDTH),
                "wrong explorer work",
            )
        for k, a, b in (
            ("gap_vs_equal", 2, 0),
            ("transfer_vs_equal", 4, 0),
            ("gap_vs_transfer", 2, 4),
        ):
            d = cols[..., a] - cols[..., b]
            p = row["comparisons"][k]
            require(
                d.sum(axis=(0, 2)).tolist() == p["batch_hit_changes"]
                and int((d > 0).sum()) == p["better"]
                and int((d < 0).sum()) == p["worse"],
                "wrong explorer delta",
            )
    js = (
        "const batchScores = "
        + json.dumps(summary, sort_keys=True, separators=(",", ":"))
        + "\n"
    )
    save_or_compare(site, "batch-data.js", js.encode(), write)
    save_or_compare(site, "batches.csv", f.getvalue().encode(), write)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    build(parser.parse_args().write)
