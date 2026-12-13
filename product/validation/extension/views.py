"""Generate the public comparison module directly from the verified results."""

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def build(data):
    core = {k: v for k, v in data.items() if k not in ("details", "rows")}
    d = data["details"]
    views = []
    labels = [r[0] for r in data["rows"]]

    def add(title, caption, rows=None, metric=None, unit=None, digits=None):
        active = rows if rows is not None else data["rows"]
        if len({r[0] for r in active}) != len(active) or len(active) < 2:
            raise ValueError(title)
        for r in active:
            if len(r) == 4 and not r[3][0] <= r[1] <= r[3][1]:
                raise ValueError(r)
        views.append(
            {
                "name": title,
                "note": caption,
                "rows": active,
                "metric": metric or data["metric"],
                "unit": data["unit"] if unit is None else unit,
                "digits": data["digits"] if digits is None else digits,
            }
        )

    tag, teaser, button = (
        "165,888 searches",
        "At matched recall, adaptive search was faster at the median and slower at the 95th percentile.",
        "Inspect latency",
    )
    add(
        "Tail latency",
        "Lower is faster. The fixed mixture matches measured recall in expectation. The swept condition touches 64 MiB between calls.",
    )
    for key, name in [
        ("fixed_adaptive_us", "Matched recall"),
        ("frozen_weight_us", "Calibration only"),
    ]:
        for column, quant in enumerate(["Median", "95th percentile"]):
            if not column or key == "frozen_weight_us":
                extra = (
                    f"Calibration fixes the baseline before the test. The mixture attained {d['test_pct_for_frozen_mix']:.3f}% recall versus 99.572% adaptive."
                    if key == "frozen_weight_us"
                    else "Each comparison uses the same queries. These are single-worker timings on the recorded machine."
                )
                add(
                    name + " · " + quant,
                    extra,
                    [
                        [
                            labels[j * 2 + i],
                            row[column],
                            f"Median {row[0]:.3f} µs · 95th percentile {row[1]:.3f} µs",
                        ]
                        for j, cache in enumerate(["Warm", "Swept"])
                        for i, row in enumerate(d[cache][key])
                    ],
                    quant + " query latency (µs)",
                    digits=3,
                )
    add(
        "Paired changes",
        "Positive values mean adaptive search took longer. Intervals use the paired resampling procedure described in the source.",
        [
            [
                cache + " · " + q,
                round(
                    d[cache]["fixed_adaptive_us"][1][i]
                    - d[cache]["fixed_adaptive_us"][0][i],
                    5,
                ),
                "Adaptive minus the matched mixture",
                d[cache]["delta_us_95"][i],
            ]
            for cache in ["Warm", "Swept"]
            for i, q in enumerate(["Median", "95th percentile"])
        ],
        "Change in latency (µs)",
        digits=3,
    )
    core.update(
        {
            "key": "search",
            "tag": tag,
            "teaser": teaser,
            "action": button,
            "filter": "Measure",
            "code": "https://github.com/limingrui679-design/exact-ranked-retrieval/tree/main/product/validation/extension",
            "views": views,
        }
    )
    return core


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--public", type=Path, default=(HERE / "../../public").resolve()
    )
    a = parser.parse_args()
    src = HERE / "results.json"
    module = build(json.loads(src.read_text(encoding="utf-8")))
    text = (
        "// Generated from product/validation/extension/results.json by views.py.\nexport default "
        + json.dumps(module, ensure_ascii=False, indent=2, allow_nan=False)
        + ";\n"
    )
    js = a.public / "extension.js"
    raw = a.public / "extension.json"
    if a.check:
        if (
            js.read_text(encoding="utf-8") != text
            or raw.read_bytes() != src.read_bytes()
        ):
            raise SystemExit("The public views or the machine-readable results changed")
    else:
        js.write_text(text, encoding="utf-8")
        raw.write_bytes(src.read_bytes())
    print(
        len(module["views"]),
        "public views checked" if a.check else "public views generated",
    )


if __name__ == "__main__":
    main()
