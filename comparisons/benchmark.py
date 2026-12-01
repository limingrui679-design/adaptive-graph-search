"""Select a measured search setting on validation, then reveal its holdout result."""

import csv
from pathlib import Path


def read(split):
    with Path(f"results/{split}.csv").open() as source:
        return {
            (r["family"], int(r["budget"]), float(r["gap"])): r
            for r in csv.DictReader(source)
        }


def measure():
    validation, holdout = read("validation"), read("holdout")
    selected = []
    for target in (0.90, 0.95, 0.98):
        for family in ("adaptive", "ef", "faiss"):
            for ceiling in (250, 400, 800):
                candidates = [
                    (key, row)
                    for key, row in validation.items()
                    if key[0] == family
                    and float(row["radius_recall"]) >= target
                    and float(row["p95_us"]) <= ceiling
                ]
                if not candidates:
                    selected.append(
                        [
                            family,
                            target,
                            ceiling,
                            "",
                            "",
                            "",
                            "",
                            "",
                            "",
                            "infeasible on validation",
                        ]
                    )
                    continue
                key, _ = min(
                    candidates,
                    key=lambda item: (float(item[1]["mean_distances"]), item[0]),
                )
                result = holdout.get(key)
                # Only preregistered validation choices have independent holdout measurements.
                if result is None:
                    selected.append(
                        [
                            family,
                            target,
                            ceiling,
                            key[1],
                            key[2],
                            "",
                            "",
                            "",
                            "",
                            "holdout unmeasured",
                        ]
                    )
                    continue
                recall, latency = (
                    float(result["radius_recall"]),
                    float(result["p95_us"]),
                )
                status = (
                    "both targets met"
                    if recall >= target and latency <= ceiling
                    else "holdout miss"
                )
                selected.append(
                    [
                        family,
                        target,
                        ceiling,
                        key[1],
                        key[2],
                        result["queries"],
                        round(recall, 6),
                        round(latency, 3),
                        round(float(result["mean_distances"]), 2),
                        status,
                    ]
                )
    return [
        "implementation",
        "target_recall",
        "latency_ceiling_us",
        "width",
        "gap",
        "heldout_queries",
        "holdout_recall",
        "holdout_p95_us",
        "mean_distances",
        "status",
    ], selected


if __name__ == "__main__":
    import csv
    import sys

    columns, records = measure()
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(columns)
    output.writerows(records)
