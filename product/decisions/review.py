"""Smallest retrospective witness sets for the six observed TREC-COVID reversals."""

import json
import math
from itertools import combinations

EPS = 1e-12


def evidence(arms, direction):
    coeff = {}
    grades = {}
    for sign, arm in zip((-direction, direction), arms, strict=True):
        if len(arm) != 10 or len({item[0] for item in arm}) != 10:
            raise ValueError("missing or duplicated rank")
        for i, (uid, _, early, late) in enumerate(arm):
            if grades.setdefault(uid, (early, late)) != (early, late) or (
                early is not None and early != late
            ):
                raise ValueError("one grade per document")
            coeff[uid] = coeff.get(uid, 0) + sign / math.log2(i + 2)
    # Unknown grades range from 0 to 3 in gain units. Normalize only when
    # displaying the observed differences. The common ideal score is positive.
    bound = math.fsum(
        min(0, 3 * c) if grades[u][0] is None else c * (2 ** grades[u][0] - 1)
        for u, c in coeff.items()
    )
    impact = {
        u: c * (2**b - 1) - min(0, 3 * c)
        for u, c in coeff.items()
        for a, b in [grades[u]]
        if a is None and b is not None
    }
    order = sorted(impact, key=lambda u: (-impact[u], u))
    margin = [
        bound + math.fsum(impact[u] for u in order[:i]) for i in range(len(order) + 1)
    ]
    minimal = next((i for i, x in enumerate(margin) if x > EPS), None)
    # Enumerate every subset from scratch. A withheld label gets the most
    # adverse grade for its joint rank in both lists.
    counts = [0] * len(margin)
    for n in range(len(margin)):
        for chosen in combinations(order, n):
            chosen = set(chosen)

            def discounted(side, chosen=chosen):
                total = 0
                for i, (u, _, a, b) in enumerate(side):
                    grade = b if u in chosen else a
                    if grade is None:
                        grade = 2 if coeff[u] < 0 else 0
                    total += (2**grade - 1) / math.log2(i + 2)
                return total

            if direction * (discounted(arms[1]) - discounted(arms[0])) > EPS:
                counts[n] += 1
    if minimal != next((i for i, n in enumerate(counts) if n), None):
        raise ValueError("subset oracle disagrees")
    return {
        "order": order,
        "min_grades": minimal,
        "guaranteed_sets": counts,
        "margin": [round(x, 9) for x in margin],
    }


def build(root):
    path = root / "results/rounds"
    rows = []
    for report in json.loads((path / "results.json").read_bytes()):
        if report["strategy"] != "longest":
            continue
        release = report["release"]
        raw = json.loads((path / f"release-{release}.json").read_bytes())
        topics = {t["topic"]: t["top"] for t in raw["topics"]}
        for t in report["topics"]:
            if not t["flip"]:
                continue
            start = t["early"][2]
            end = t["late"][2]
            if start * end >= 0:
                raise ValueError("not a strict reversal")
            witness = evidence(topics[t["topic"]], 1 if end > 0 else -1)
            if t["late_certain"] != (witness["min_grades"] is not None):
                raise ValueError("different robust winner")
            rows.append(
                dict(
                    release=release, topic=t["topic"], early=start, late=end, **witness
                )
            )
    if len(rows) != 6:
        raise ValueError("reversal roster changed")
    return rows
