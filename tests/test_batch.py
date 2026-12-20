"""Generated edge cases for quota allocation and order-preserving resumes."""

import itertools
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from comparisons.batch.study import (
    CAL,
    ROOT,
    TEST,
    allocations,
    bounds,
    features,
    fit,
    replay,
    validate,
)


class SchedulingChecks(unittest.TestCase):
    def test_full_batches_only_and_no_neighbour_interference(self):
        rng = np.random.default_rng(941)
        trial = rng.integers(1, 12, size=(96, 8, 6))
        for length in [0, 1, 31, 33, 65, 95]:
            with self.assertRaises(ValueError):
                replay(trial[:length], None)
        for table in [None, rng.integers(0, 12, (7, 12))]:
            path = replay(trial, table)
            for i in range(0, 96, 32):
                np.testing.assert_array_equal(
                    replay(trial[i : i + 32], table), path[:, i : i + 32]
                )

    def test_million_vector_summary_and_rejected_edits(self):
        import json

        from comparisons.batch.scale import ARCHIVE, DEST, frozen, summary, verify_rows

        raw = np.loadtxt(
            DEST / ARCHIVE, skiprows=1, delimiter=",", dtype=np.int64
        ).reshape(8000, 8, 6)
        verify_rows(raw)
        expected = json.loads((DEST / "sift.json").read_bytes())["scores"]
        self.assertEqual(summary(raw, allocations(frozen(), raw)), expected)
        broken = raw.copy()
        broken[0, 0, 5] = 11
        with self.assertRaises(ValueError):
            verify_rows(broken)
        broken = raw.copy()
        broken[-1, 0, 0] += 1
        with self.assertRaises(ValueError):
            verify_rows(broken)

    def test_knapsack_matches_all_triplets(self):
        rng = np.random.default_rng(59)
        profiles = np.sort(rng.integers(11, size=(10, 3, 8)), axis=-1)
        expected = [
            [
                max(
                    sum(int(g[i, j]) for i, j in enumerate(path))
                    for path in itertools.product(range(8), repeat=3)
                    if sum(path) == 3 * t
                )
                for g in profiles
            ]
            for t in range(8)
        ]
        np.testing.assert_array_equal(bounds(profiles, 3, range(8)), expected)

    def test_thresholds_and_ties(self):
        cells = np.array(
            [[1, x, 100, n, 0, 0] for x, n in [(99, 0), (100, 1), (108, 2), (125, 3)]]
        )
        np.testing.assert_array_equal(features(cells)[1], [0, 4, 7, 11])
        flat = np.zeros((TEST, 8, 6), int)
        rules = np.zeros((3, 7, 12), int)
        schedules = allocations(rules, flat)
        for a in schedules:
            np.testing.assert_array_equal(a, schedules[0])

    def test_schedule_is_blind_to_test_labels_and_unreachable_states(self):
        rng = np.random.default_rng(27)
        training = rng.integers(1, 10, size=(CAL, 8, 6))
        training[..., 5].sort(axis=1)
        rules = np.stack(
            [fit(training, False), fit(training, True), fit(training, True)]
        )
        rows = rng.integers(1, 12, size=(TEST, 8, 6))
        start = allocations(rules, rows)
        rows[..., 4:6] = rng.integers(0, 1000, size=(TEST, 8, 2))
        np.testing.assert_array_equal(start, allocations(rules, rows))
        for index, table in [(1, None), (3, rules[1])]:
            changed = rows.copy()
            changed[np.arange(8)[None, :] > start[index, 0, :, None]] = 99
            np.testing.assert_array_equal(replay(changed, table)[0], start[index, 0])

    def test_inconsistent_radius_fails(self):
        rows = np.full((TEST + CAL, 8, 6), [2, 3, 6, 4, 5, 8])
        validate(rows)
        for field, value in enumerate([3, -1, 4, 33, 6, 10]):
            changed = rows.copy()
            changed[-1, -1, field] = value
            with self.assertRaises(ValueError):
                validate(changed)

    def test_resume_and_reject_truncated_index(self):
        rng = np.random.default_rng(13)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, q, index = [root / f for f in ("base", "q", "index")]
            for path, n in [(base, 1200), (q, 1056)]:
                path.write_bytes(
                    struct.pack("<2I", n, 16)
                    + rng.integers(0, 256, (n, 16), dtype=np.uint8).tobytes()
                )
            subprocess.run(
                [ROOT / "build/ann", "build", base, index, "12", "48", "7"],
                capture_output=True,
                check=True,
            )
            cmd = [ROOT / "build/batch", "test", base, q, index]
            subprocess.run(cmd, check=True)
            index.write_bytes(index.read_bytes()[:-1])
            result = subprocess.run(cmd, capture_output=True)
            self.assertEqual(result.returncode, 1)
