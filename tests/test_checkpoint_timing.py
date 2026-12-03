import json
import tempfile
import unittest
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

from comparisons.timing_report import (
    CASES,
    N_QUERIES,
    PUBLISHED,
    SHORT_BLOCK,
    blocks,
    measurement_order,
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

    def test_short_blocks_balance_each_round_and_reverse_the_lead(self):
        for opener in ("sort", "counter"):
            orders = [
                measurement_order(opener, i) for i in range(N_QUERIES // SHORT_BLOCK)
            ]
            self.assertEqual(orders[0][0], opener)
            self.assertEqual(Counter(a for a, _ in orders), {"sort": 50, "counter": 50})
            for current, following in pairwise(orders):
                self.assertEqual(current, following[::-1])

    def test_two_timing_schedules_use_identical_inputs_and_revisions(self):
        full = json.loads((PUBLISHED / "run.json").read_text())
        short = json.loads(
            (PUBLISHED.with_name("checkpoint-timing-80") / "run.json").read_text()
        )
        for field in (
            "revisions",
            "input_sha256",
            "flags",
            "compiler",
            "cpu",
            "architecture",
            "os",
            "python",
            "numpy",
            "timing_scope",
            "output_digests",
        ):
            self.assertEqual(full[field], short[field], field)
        self.assertEqual(full.get("block_size", N_QUERIES), N_QUERIES)
        self.assertEqual(short["block_size"], SHORT_BLOCK)

    def test_rejects_a_block_with_different_search_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            (temp / "queries.csv.gz").symlink_to(PUBLISHED / "queries.csv.gz")
            manifest = json.loads((PUBLISHED / "run.json").read_text())
            manifest["output_digests"]["1/adaptive-192-0"]["sort"] = "0" * 64
            (temp / "run.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "Output fingerprint"):
                reports(temp)
