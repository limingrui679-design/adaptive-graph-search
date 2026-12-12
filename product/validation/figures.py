"""Translate checked study outputs into public comparison views."""

import json
import math
import sys
from pathlib import Path


def row(name, val, note, ci=None):
    return [name, val, *(ci or [None, None]), note]


def chart(
    label,
    axis,
    unit,
    note,
    question,
    read,
    rows,
    goal=0,
    step=0.1,
    precision=2,
    lower=False,
):
    assert rows and len({r[0] for r in rows}) == len(rows)
    assert all(math.isfinite(r[1]) and (r[2] is None or r[3] >= r[2]) for r in rows)
    return dict(
        id=label.lower().replace(" ", "-"),
        label=label,
        axis=axis,
        unit=unit,
        note=note,
        question=question,
        read=read,
        rows=rows,
        goal=goal,
        step=step,
        precision=precision,
        direction="le" if lower else "ge",
    )


def story(tag, title, lead, source, method, scope, views):
    return dict(
        tag=tag,
        title=title,
        lead=lead,
        source=source,
        method=method,
        scope=scope,
        views=views,
    )


def build(x):
    g = x["graph"]
    t = g["targets"][2]
    assert t["target_pct"] == 98.75 and t["test"]["recall_pct"] == 98.53
    names = ["Stop early", "Continue selectively", "Full search"]
    trio = [g["adaptive"], t["test"], g["full"]]
    exact = x["papers"]["test"]
    return story(
        "SIFT1M · 4,000 evaluation queries",
        "Which searches deserve more time?",
        "A rule learned from earlier queries spends extra work on 855 searches. It saves 19.65% of distance calculations, yet recall falls from 98.83% in calibration to 98.53% on test queries.",
        "SIFT1M · archived graph traces / SciFact · separate exact retrieval benchmark",
        "Split 8,000 traces into 2,000 for fitting, 2,000 for calibration and 4,000 for evaluation. Rank stopping-depth and cost groups by the extra neighbours recovered per distance calculation. The calibration set decides which groups continue to 192 expansions.",
        "Only 157 of the 855 continuations improve the top ten. The 21 splits reuse the same queries. These are sensitivity checks on an existing archive. Computation counts and measured paper retrieval latencies have different units.",
        [
            chart(
                "Recall",
                "Recall at ten on held-out queries",
                "percent recall",
                "Detail scale from 97.5% to 100%. Changing the line leaves the policy fixed.",
                "What is the price of a missed neighbour?",
                "At 98.75%, the selective rule misses its target. Its 98.53% recall still beats the 98.37% expected from random continuation at the same average cost.",
                [
                    row(
                        n,
                        z["recall_pct"],
                        f"{z['mean_calls']:,.1f} distance calls per query",
                    )
                    for n, z in zip(names, trio)
                ],
                98.75,
                0.01,
                3,
            ),
            chart(
                "Work saved",
                "Distance calculations per query",
                "calls per query",
                "The uniform full run continues to 192 expansions for every query.",
                "Which approach fits the compute budget?",
                "A strict cost ceiling may rule out the most exhaustive option. Compare the accepted approaches against recall before choosing a threshold.",
                [
                    row(n, v["mean_calls"], f"{v['recall_pct']:.3f}% recall at ten")
                    for n, v in zip(names, trio)
                ],
                2200,
                10,
                1,
                True,
            ),
            chart(
                "Target gap",
                "Test recall minus calibration target",
                "percentage points",
                "Each row uses its own calibration target and frozen selection rule.",
                "Can calibration guarantee the target?",
                "Only the least demanding target passed on this split. Even continuing every query reaches less than 99% on these test rows.",
                [
                    row(
                        f"{r['target_pct']:.2f}% target",
                        r["test"]["recall_pct"] - r["target_pct"],
                        f"{r['calibration']['recall_pct']:.3f}% calibration · {r['test']['recall_pct']:.3f}% test",
                    )
                    for r in g["targets"]
                ],
                0,
                0.01,
                3,
            ),
            chart(
                "Split stability",
                "Successful splits out of 21",
                "splits",
                "Success requires reaching the target in calibration and then again on test.",
                "Does a different split rescue the rule?",
                f"At 99%, only one split clears both stages. In a separate SciFact check, the dense scorer was fastest on {exact['constant_fastest']} of {exact['queries']} held-out queries. A more complex text router brought no gain.",
                [
                    row(
                        f"{s['target_pct']:.2f}% target",
                        s["met_when_qualified"],
                        f"{s['qualified']} qualified in calibration · {s['partitions']} splits",
                    )
                    for s in g["sensitivity"]
                ],
                18,
                1,
                0,
            ),
        ],
    )


HERE = Path(__file__).resolve().parent
MODEL = {
    "name": "Ranked Retrieval",
    "key": "search",
    "ink": "#2e409e",
    "pale": "#e9ecff",
    "bg": "#192457",
    "accent": "#adbaff",
    "headline": "Go deeper on the right queries.",
    "context": "SIFT1M  /  4,000 test queries",
    "cap": "Recall at ten versus a 98.75% target",
    "nav": "Search costs",
    "repo": "https://github.com/limingrui679-design/exact-ranked-retrieval/tree/main/product/validation",
}


def payload():
    base = json.loads((HERE / "results.json").read_text())
    return dict(**MODEL, **build(base))


if __name__ == "__main__":
    data = payload()
    out = HERE / "evidence.json"
    if "--check" in sys.argv:
        if data != json.loads(out.read_text()):
            raise SystemExit("Public view differs from the study")
    else:
        out.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
    print(data["key"], len(data["views"]), "comparisons")
