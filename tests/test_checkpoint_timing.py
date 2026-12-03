import json
import tempfile
import unittest
from collections import Counter, defaultdict
from pathlib import Path

from comparisons.timing_report import (
    CASES,
    PUBLISHED,
    blocks,
    percentile,
    query_order,
    reports,
)


class CheckpointTimingTest(unittest.TestCase):
    def test_paired_design_and_latency_percentile(self):
        first_counts = defaultdict(Counter)
        for rep, case, first in blocks():
            first_counts[case][first] += 1
            a = query_order([1, 2, 3, 4], rep, case)
            self.assertEqual(a, query_order([4, 3, 2, 1], rep, case))
            self.assertEqual(sorted(a), [1, 2, 3, 4])
        self.assertEqual(set(first_counts), set(CASES))
        for order in first_counts.values():
            self.assertEqual(order, {"sort": 4, "counter": 4})
        self.assertEqual(percentile([100, 200, 10000], 50), 200)
        self.assertEqual(percentile([100, 200, 10000], 95), 9020)

    def test_rejects_a_block_with_different_search_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            (temp / "queries.csv.gz").symlink_to(PUBLISHED / "queries.csv.gz")
            manifest = json.loads((PUBLISHED / "run.json").read_text())
            manifest["output_digests"]["1/adaptive-192-0"]["sort"] = "0" * 64
            (temp / "run.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "Output fingerprint"):
                reports(temp)
