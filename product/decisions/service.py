"""Measure threshold crossings in paired SIFT1M queries. Resample whole batches."""

import csv
import gzip
import hashlib
import heapq
import json
import random
from fractions import Fraction


def percentile(values, num):
    xs = sorted(values)
    pos = (len(xs) - 1) * num
    i, r = divmod(pos, 1000)
    return (xs[i] * (1000 - r) + xs[i + 1] * r) / 1000


def replay(rows):
    # Exact rational scores, then fewer steps and smaller query index.
    pending = []

    def push(i, step):
        _, near, kth, *_ = rows[i][step]
        heapq.heappush(pending, (Fraction(near, max(1, kth)), step, i))

    paths = [0] * 32
    for i in range(32):
        push(i, 0)
    for n in range(1, 193):
        _, step, i = heapq.heappop(pending)
        paths[i] = step + 1
        if step < 6:
            push(i, step + 1)
        if n % 64 == 0:
            if sum(paths) != n:
                raise ValueError("unequal budget")
            yield [(row[n // 32][-1], row[paths[j]][-1]) for j, row in enumerate(rows)]


def build(root):
    folder = root / "comparisons/batch/results"
    original = json.loads((folder / "sift.json").read_bytes())
    raw = gzip.decompress((folder / "sift.csv.gz").read_bytes())
    if hashlib.sha256(raw).hexdigest() != original["rows_sha256"]:
        raise ValueError("SIFT file changed")
    lines = [list(map(int, r)) for r in list(csv.reader(raw.decode().splitlines()))[1:]]
    if len(lines) != 8000 * 8:
        raise ValueError("incomplete prefixes")
    queries = [lines[i : i + 8] for i in range(0, len(lines), 8)]
    batches = [list(replay(queries[i : i + 32])) for i in range(0, len(queries), 32)]
    rng = random.Random(91751)
    draws = [rng.choices(range(250), k=250) for _ in range(4096)]
    scores = []
    for i, base in enumerate(original["scores"]):
        sample = [batch[i] for batch in batches]
        counts = [[0] * 11 for _ in range(11)]
        for b in sample:
            for old, new in b:
                counts[old][new] += 1
        flat = [p for b in sample for p in b]
        if [sum(c) for c in zip(*flat, strict=True)] != [
            base["credits"][k] for k in ("equal", "gap")
        ]:
            raise ValueError("native hit counts do not match")
        thresholds = []
        for k in range(1, 11):
            up = sum(a < k <= b for a, b in flat)
            down = sum(b < k <= a for a, b in flat)
            local = [sum((b >= k) - (a >= k) for a, b in pairs) for pairs in sample]
            if sum(local) != up - down:
                raise ValueError("threshold mismatch")
            totals = [sum(map(local.__getitem__, d)) for d in draws]
            thresholds.append(
                {
                    "k": k,
                    "up": up,
                    "down": down,
                    "range_pp": [
                        round(percentile(totals, p) / 80, 6) for p in (25, 975)
                    ],
                }
            )
        if (thresholds[8]["up"], thresholds[8]["down"]) != (
            base["nine_gained"],
            base["nine_lost"],
        ):
            raise ValueError("nine-hit check failed")
        scores.append(
            {"budget": base["budget"], "matrix": counts, "thresholds": thresholds}
        )
    return scores
