"""Produce the public performance tables and paired intervals from saved observations."""

import argparse
import csv
import gzip
import json
from pathlib import Path

import numpy as np

LABELS = {
    "adaptive": "Adaptive (stability + gap)",
    "ef": "Fixed HNSW ef",
    "faiss": "Faiss HNSWFlat",
    "fixed": "Fixed expansions",
    "gap": "Gap only",
}


def key(row):
    return f"{row['family']}-{int(row['budget'])}-{float(row['gap']):g}"


def table(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def observations(root, code):
    with gzip.open(root / "observations" / (code + ".csv.gz"), "rt") as stream:
        return list(csv.DictReader(stream))


def save_table(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def cohort_metrics(batch):
    ns = [[int(r[f"pass_{i}_ns"]) for i in range(1, 4)] for r in batch]
    return (
        np.mean([int(r["radius_hits"]) for r in batch]) / 10,
        np.mean([int(r["distance_calls"]) for r in batch]),
        np.median(np.median(ns, axis=1)) / 1000,
    )


def paired(first, second):
    if [r["query_id"] for r in first] != [r["query_id"] for r in second]:
        raise ValueError("paired comparisons require identical query order")
    a = np.array(
        [[int(r["radius_hits"]) / 10, int(r["distance_calls"])] for r in first]
    )
    b = np.array(
        [[int(r["radius_hits"]) / 10, int(r["distance_calls"])] for r in second]
    )
    difference = a - b
    rng = np.random.default_rng(7319)
    samples = []
    for _ in range(25):
        indices = rng.integers(0, len(a), size=(40, len(a)))
        samples.append(np.mean(difference[indices], axis=1))
    lo, hi = np.quantile(np.concatenate(samples), [0.025, 0.975], axis=0)
    rec, work = np.mean(difference, axis=0)
    return {
        "recall_difference": float(rec),
        "recall_lo": float(lo[0]),
        "recall_hi": float(hi[0]),
        "distance_difference": float(work),
        "distance_lo": float(lo[1]),
        "distance_hi": float(hi[1]),
        "matched_within_0_2pp": bool(abs(rec) <= 0.002 + 1e-12),
    }


def figure(root, locked, summary):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["svg.hashsalt"] = "adaptive-graph-search"
    fig, ax = plt.subplots(figsize=(8.4, 4.6), layout="constrained")
    colors = {
        "adaptive": "#00725a",
        "ef": "#3f5baa",
        "fixed": "#694788",
        "faiss": "#c16d11",
        "gap": "#6c6f73",
    }
    modes = {"adaptive": "o", "ef": "s", "fixed": "^", "faiss": "D", "gap": "x"}
    for family, label in LABELS.items():
        rows = {key(r): summary[key(r)] for r in locked if r["family"] == family}
        data = sorted(
            [
                (float(v["mean_distances"]), 100 * float(v["radius_recall"]))
                for v in rows.values()
            ]
        )
        ax.plot(
            [x for x, _ in data],
            [y for _, y in data],
            marker=modes[family],
            color=colors[family],
            label=label,
            lw=1.3,
            ms=6,
            linestyle="--" if family == "gap" else "-",
        )
    ax.set_xlabel("Mean descriptor distance evaluations per query")
    ax.set_ylabel("Tie-aware recall@10 (%)")
    ax.set_title(
        "Held-out search quality at validation-selected operating points",
        loc="left",
        pad=12,
    )
    ax.grid(axis="both", alpha=0.2)
    ax.legend(fontsize=8, frameon=False, ncol=2)
    ax.spines[["top", "right"]].set_visible(False)
    output = root / "holdout-frontier.svg"
    fig.savefig(output, metadata={"Date": None})
    output.write_text("\n".join(line.rstrip() for line in output.read_text().splitlines()) + "\n")
    fig.savefig(root / "holdout-frontier.png", dpi=160, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    root = args.results
    locked = json.loads((root / "selection.json").read_text())
    env = json.loads((root / "environment.json").read_text())
    exact = json.loads((root / "exact.json").read_text())
    summary = {key(r): r for r in table(root / "holdout.csv")}
    cache = {code: observations(root, code) for code in summary}
    pairs = []
    stops = []
    cohorts = []
    report = []
    report.extend(
        [
            "# SIFT1M results",
            "",
            (
                "Each row uses a policy selected on 2,000 separate calibration queries. "
                "Both graphs index the same one million descriptors. The held-out evaluation uses "
                "8,000 official queries and three single-threaded timing passes."
            ),
            "",
            "| Calibration target | Method | Budget / gap | Validation recall | Holdout recall | ID recall | Median µs | p95 µs | Mean distances |",
            "|---:|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for target in (0.9, 0.95, 0.98):
        group = {r["family"]: r for r in locked if r["target"] == target}
        adaptive = group["adaptive"]
        for family, label in LABELS.items():
            item = group[family]
            row = summary[key(item)]
            param = (
                f"gap {item['gap']:g}"
                if family in ("gap", "adaptive")
                else str(item["budget"])
            )
            report.append(
                f"| {target:.0%} | {label} | {param} | {item['validation_recall']:.2%} | "
                f"{float(row['radius_recall']):.2%} | {float(row['id_recall']):.2%} | "
                f"{float(row['median_us']):.1f} | {float(row['p95_us']):.1f} | {float(row['mean_distances']):,.0f} |"
            )
            if family != "adaptive":
                pairs.append(
                    {
                        "target": target,
                        "adaptive": key(adaptive),
                        "comparator": key(item),
                        **paired(cache[key(adaptive)], cache[key(item)]),
                    }
                )
        records = cache[key(adaptive)]
        fixed_ef = cache[key(group["ef"])]
        assert [r["query_id"] for r in records] == [r["query_id"] for r in fixed_ef]
        for depth in sorted({int(r["expansions"]) for r in records}):
            members = [
                i for i, r in enumerate(records) if int(r["expansions"]) == depth
            ]
            subset = [records[i] for i in members]
            peer = [fixed_ef[i] for i in members]
            stops.append(
                {
                    "target": target,
                    "policy": key(adaptive),
                    "expanded": depth,
                    "queries": len(subset),
                    "share": len(subset) / len(records),
                    "radius_recall": np.mean(
                        [int(r["radius_hits"]) / 10 for r in subset]
                    ),
                    "mean_distances": np.mean(
                        [int(r["distance_calls"]) for r in subset]
                    ),
                }
            )
            ar, aw, at = cohort_metrics(subset)
            fr, fw, ft = cohort_metrics(peer)
            cohorts.append(
                {
                    "target": target,
                    "adaptive": key(adaptive),
                    "fixed_ef": key(group["ef"]),
                    "expansions": depth,
                    "n": len(members),
                    "share": len(members) / len(records),
                    "adaptive_recall": ar,
                    "fixed_ef_recall": fr,
                    "adaptive_distances": aw,
                    "fixed_ef_distances": fw,
                    "adaptive_median_us": at,
                    "fixed_ef_median_us": ft,
                }
            )
    total = env["custom"]["graph_bytes"] + env["custom"]["descriptor_bytes"]
    report.extend(
        [
            "",
            "## Build and exact-search reference",
            "",
            f"- The custom graph and its descriptors occupy {total / 2**20:.1f} MiB. Graph construction took {env['custom']['build_seconds']:.1f} seconds.",
            (
                f"- The Faiss index with float32 descriptors occupies {env['faiss_graph']['index_bytes_including_vectors'] / 2**20:.1f} MiB. "
                f"Construction took {env['faiss_graph']['build_seconds']:.1f} seconds."
            ),
            (
                f"- Independent exact search checked the official tenth-neighbor radius on all {exact['all_official_queries']:,} queries. "
                f"The fixed 200-query latency sample had a median of {exact['median_us'] / 1000:.2f} ms and a p95 of {exact['p95_us'] / 1000:.2f} ms."
            ),
            (
                f"- Measurements used {env['search_threads']} search thread on {env['processor']}. Size includes the serialized index and stored descriptors. "
                "Shared libraries, process overhead and reusable query scratch are additional."
            ),
            "",
            f"Separate warmed processes added {env['memory_probe']['custom']['rss_increment_bytes'] / 2**20:.1f} MiB of resident memory for the custom graph and {env['memory_probe']['faiss']['rss_increment_bytes'] / 2**20:.1f} MiB for Faiss. The measurements include query scratch, result buffers and allocator effects after 128 warm-up queries.",
            "",
            (
                f"Directed traversal across the layers reaches {env['graph_structure']['reachable_via_layers']:,} indexed rows. "
                f"The remaining {len(env['graph_structure']['exact_tail_ids'])} rows are scored directly on every sealed-index query. "
                "The [topology report](topology.json) lists every affected row and its self-query outcome."
            ),
            "",
            "## When does adaptivity help?",
            "",
            (
                "A comparison below meets the matched-recall criterion when the two measured holdout recalls are within 0.2 percentage points. "
                "Differences equal adaptive minus comparator. Brackets give 95% paired bootstrap intervals across queries."
            ),
            "",
            "| Target | Comparator | Recall difference (pp) | Distances per query, difference [95% interval] | Matched recall |",
            "|---:|---|---:|---:|---|",
        ]
    )
    for row in pairs:
        family = row["comparator"].split("-")[0]
        report.append(
            f"| {row['target']:.0%} | {LABELS[family]} | {100 * row['recall_difference']:+.2f} | "
            f"{row['distance_difference']:+.0f} [{row['distance_lo']:+.0f}, {row['distance_hi']:+.0f}] | "
            f"{'yes' if row['matched_within_0_2pp'] else 'no'} |"
        )
    report.extend(
        [
            "",
            "## Which queries used less work?",
            "",
            (
                "For the 98% target, the adaptive stopping depth groups the same held-out queries "
                "for both policies. Depth is known after running the adaptive policy. The table shows "
                "where it saved distance calculations and where it spent extra work."
            ),
            "",
            "| Expansions | Queries | Adaptive recall | Fixed ef recall | Adaptive distances | Fixed ef distances | Adaptive median µs | Fixed ef median µs |",
            "|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in (r for r in cohorts if r["target"] == 0.98):
        report.append(
            f"| {row['expansions']} | {row['n']:,} | {row['adaptive_recall']:.2%} | "
            f"{row['fixed_ef_recall']:.2%} | {row['adaptive_distances']:,.0f} | "
            f"{row['fixed_ef_distances']:,.0f} | {row['adaptive_median_us']:.1f} | "
            f"{row['fixed_ef_median_us']:.1f} |"
        )
    report.extend(
        [
            "",
            (
                "[Query stopping depths](stopping.csv) · [Costs within each cohort](cohorts.csv) · [Paired intervals](paired.csv) · "
                "[All calibration settings](validation.csv) · [Holdout observations](observations/)"
            ),
            "",
        ]
    )
    (root / "REPORT.md").write_text("\n".join(report))
    save_table(root / "paired.csv", pairs)
    save_table(root / "stopping.csv", stops)
    save_table(root / "cohorts.csv", cohorts)
    figure(root, locked, summary)


if __name__ == "__main__":
    main()
