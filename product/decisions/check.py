"""Rebuild local data and reconcile the complete product with its detail pages."""

import argparse
import json
import math
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent / "public"


def data(stem):
    text = (PUBLIC / (stem + "-data.js")).read_text(encoding="utf-8")
    return json.loads(text.split(" = ", 1)[1].strip().removesuffix(";"))


def require(condition, label):
    if not condition:
        raise ValueError(label)


def paper_counts(rows):
    topics = {
        (r["release"], t["topic"]): (t, arms)
        for r in data("rounds")
        if r["strategy"] == "longest"
        for t, arms in zip(r["topics"], r["ranks"], strict=True)
        if t["flip"]
    }
    require(len(topics) == len(rows) == 6, "expected six strict reversals")
    for row in rows:
        t, arms = topics.pop((row["release"], row["topic"]))
        require(
            t["early"][2] == row["early"]
            and t["late"][2] == row["late"]
            and row["early"] * row["late"] < 0,
            "different ranking",
        )
        order = row["order"]
        require(
            sorted(order)
            == sorted(
                {
                    uid
                    for arm in arms
                    for uid, e, l in arm
                    if e is None and l is not None
                }
            ),
            "wrong newly assessed paper",
        )
        counts = row["guaranteed_sets"]
        n = len(order)
        require(len(counts) == len(row["margin"]) == n + 1, "missing subset sizes")
        for i, hit in enumerate(counts):
            require(
                0 <= hit <= math.comb(n, i) and bool(hit) == (row["margin"][i] > 0),
                "subset bounds",
            )
            if i:
                require(
                    i * hit >= (n - i + 1) * counts[i - 1],
                    "a known winner changed after adding evidence",
                )
        require(
            row["min_grades"] == next((i for i, v in enumerate(counts) if v), None)
            and t["late_certain"] == bool(counts[-1]),
            "witness size",
        )


def transitions(rows):
    for r, detail in zip(rows, data("scale"), strict=True):
        m = r["matrix"]
        require(
            r["budget"] == detail["budget"]
            and len(m) == 11
            and all(len(a) == 11 and min(a) >= 0 for a in m)
            and sum(map(sum, m)) == 8000,
            "matrix totals",
        )
        credits = detail["credits"]
        require(
            sum(i * sum(a) for i, a in enumerate(m)) == credits["equal"]
            and sum(j * sum(b) for j, b in enumerate(zip(*m))) == credits["gap"],
            "hit totals",
        )
        require(len(r["thresholds"]) == 10, "missing thresholds")
        for k, t in enumerate(r["thresholds"], 1):
            up = sum(sum(a[k:]) for a in m[:k])
            down = sum(sum(a[:k]) for a in m[k:])
            lo, hi = t["range_pp"]
            require(
                (t["k"], t["up"], t["down"]) == (k, up, down)
                and -100 <= lo <= hi <= 100,
                "threshold counts",
            )
        require(
            sum(t["up"] - t["down"] for t in r["thresholds"])
            == credits["gap"] - credits["equal"],
            "integral over thresholds",
        )


def check():
    if sys.version_info < (3, 11):
        raise SystemExit("Use Python 3.11 or newer for the study replays.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--also",
        action="append",
        type=Path,
        default=[],
        help="Additional checkout for rebuilding a companion dataset",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Refresh results for available sources after checking the underlying data",
    )
    args = parser.parse_args()
    payload = data("decision")
    jobs = {
        "papers": ("review.py", "results/rounds/results.json", paper_counts),
        "graph": ("service.py", "comparisons/batch/results/sift.csv.gz", transitions),
    }
    require(sorted(payload) == sorted(jobs), "incomplete study")
    roots = [HERE.parent.parent] + [x.resolve() for x in args.also]
    for key, (script, source, guard) in jobs.items():
        local = [root for root in roots if (root / source).is_file()]
        for root in local:
            build = runpy.run_path(str(HERE / script))["build"]
            result = build(root)
            if args.write:
                payload[key] = result
            require(result == payload[key], key + " recomputation differs")
        guard(payload[key])
        print(
            key,
            "source replay and independent totals"
            if local
            else "companion totals only",
        )
    require((roots[0] / jobs["graph"][1]).is_file(), "primary raw archive required")
    for extra in roots[1:]:
        require(
            any((extra / s).is_file() for _, s, _ in jobs.values()),
            "unrecognized companion",
        )
    if args.write:
        (PUBLIC / "decision-data.js").write_text(
            "export const measurements = "
            + json.dumps(payload, separators=(",", ":"))
            + ";\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    check()
