"""Check the experimental units and timing failures without a SIFT download."""

import csv
import gzip
import tempfile
import unittest
from pathlib import Path

from comparisons import hardware as h


class HardwareTests(unittest.TestCase):
    def test_crossover(self):
        ids = range(8000)
        blocks = list(h.schedule(ids))
        self.assertEqual(len(blocks), 800)
        for rep in range(0, 8, 2):
            a = [(slot, b) for r, slot, b in blocks if r == rep]
            b = [(1 - slot, b) for r, slot, b in blocks if r == rep + 1]
            self.assertEqual(a, b)
            self.assertEqual(sorted(q for _, chunk in a for q in chunk), list(ids))
            self.assertEqual(sum(slot * len(chunk) for slot, chunk in a), 4000)

    def test_raw_record_integrity(self):
        ids = [7, 5, 2]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / h.RAW
            rows = [
                (p, q, h.METHODS[k], 13, 15)
                for p, k, block in h.schedule(ids)
                for q in block
            ]

            def save(items):
                with gzip.open(path, "wt", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(h.HEADER)
                    w.writerows(items)

            save(rows)
            self.assertEqual(set(h.read_times(path, ids)), set(ids))
            for changed in (
                rows[:-1],
                rows + rows[:1],
                [rows[1], *rows[1:]],
                [(*rows[0][:3], 0, 1), *rows[1:]],
                [(0, rows[0][1], "ef", 3, 4), *rows[1:]],
            ):
                save(changed)
                with self.assertRaises(ValueError):
                    h.read_times(path, ids)

    def test_boundary_and_units(self):
        # Accepted at exactly nine hits and 250,000 ns. Query 3 fails by half a nanosecond.
        raw = {
            q: [(k % 2, 250000 + int(q == 3 and k % 2 == 0), 250000) for k in range(8)]
            for q in range(5)
        }
        hits = [dict(enumerate(a)) for a in ((9, 8, 10, 10, 8), (7, 9, 10, 10, 8))]
        s = h.summarize(raw, hits)
        self.assertEqual(
            s["deadlines_us"]["250"],
            {
                "adaptive_only": 1,
                "ef_only": 2,
                "both": 1,
                "neither": 1,
                "adaptive": 2,
                "ef": 3,
                "delta": -1,
            },
        )
        self.assertEqual(s["deadlines_us"]["100"]["neither"], 5)
        self.assertEqual(s["adaptive"]["by_position_250"], {"first": 2, "second": 3})
        self.assertEqual(s["adaptive"]["per_pass_250"], [2, 3] * 4)
        with self.assertRaisesRegex(ValueError, "cohorts"):
            h.summarize(raw, [{}, {}])
        raw[1][0] = (1, 2, 3)
        with self.assertRaisesRegex(ValueError, "order"):
            h.summarize(raw, hits)

    def test_reference_is_frozen(self):
        a, b = h.reference()
        self.assertEqual(a.keys(), b.keys())
        self.assertEqual(sum(a[i][-2] - b[i][-2] for i in a), -1144225)
        self.assertEqual(
            h.fingerprints((a, b))[h.POLICIES[0]],
            "6a8bbf9c38a877edb42bf870459e2c5e07f10cd0139310a3c06b5859b4278ae4",
        )
