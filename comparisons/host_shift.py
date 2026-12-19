"""Reconstruct host disagreements and exact deadline sensitivity from raw timings."""

import argparse
import json
from bisect import bisect_right
from statistics import median

from .hardware import POLICIES, RAW, ROOT, check, read_times, reference
from .query_service import measurements

HOSTS = ROOT / "comparisons/hosts"
REVISION = "fe4057f07e3acaf8a54a72b883a9e13ff9f8ce96"
RUN = "50502803527"
ORDER = ("neither", "ef_only", "adaptive_only", "both")
T = 250000


def margin(a, b, limit=T):
    """Smallest integer ns displacement permitting a tie or reversal, accuracy held fixed."""
    a, b = sorted(a), sorted(b)

    def difference(delta):
        # Delay all winners, accelerate all challengers. Both boundary tests are inclusive.
        return bisect_right(a, limit - delta) - bisect_right(b, limit + delta)

    if difference(0) < 0:
        a, b = b, a
    if difference(0) == 0:
        return {"first_nonstrict_ns": 0, "at": 0}
    lo, hi = 0, limit
    if difference(hi) > 0:
        raise ValueError("Expected strictly positive timings")
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if difference(mid) > 0:
            lo = mid
        else:
            hi = mid
    return {"first_nonstrict_ns": hi, "before": difference(lo), "at": difference(hi)}


def panel(folder, arch):
    summary = check(folder)
    meta = json.loads((folder / "run.json").read_text())
    if (meta["revision"], meta["run"], meta["architecture"]) != (REVISION, RUN, arch):
        raise ValueError("Wrong host or source revision")
    raw = read_times(folder / RAW, reference()[0])
    times = []
    for i, key in enumerate(POLICIES):
        obs = measurements(key)
        times.append(
            {
                q: median(row[i + 1] for row in seq)
                for q, seq in raw.items()
                if obs[q][0] >= 9
            }
        )
    eligible = [{q for q, t in item.items() if t <= T} for item in times]
    statuses = {q: 2 * int(q in eligible[0]) + int(q in eligible[1]) for q in raw}
    a, b = summary["adaptive"], summary["ef"]
    deltas = [x - y for x, y in zip(a["per_pass_250"], b["per_pass_250"], strict=True)]
    return statuses, {
        "worst_case": margin(*[v.values() for v in times]),
        "adaptive_minus_ef_passes": deltas,
        "first": a["by_position_250"]["first"] - b["by_position_250"]["first"],
        "second": a["by_position_250"]["second"] - b["by_position_250"]["second"],
    }


def compute():
    mac, m = panel(HOSTS / "macos", "arm64")
    linux, l = panel(HOSTS / "ubuntu", "x86_64")
    if mac.keys() != linux.keys():
        raise ValueError("Unmatched query IDs")
    cross = [[0] * 4 for _ in range(4)]
    for q in mac:
        cross[mac[q]][linux[q]] += 1
    return {"macos": m, "ubuntu": l, "order": ORDER, "mac_rows_ubuntu_columns": cross}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    result = json.dumps(compute(), indent=2) + "\n"
    dest = HOSTS / "paired.json"
    if args.write:
        dest.write_text(result)
    elif result != dest.read_text():
        raise SystemExit("Different host comparison")
    print(result)
