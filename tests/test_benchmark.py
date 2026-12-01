"""Exercise both native bindings and selection with a small, deterministic fixture."""

import csv
import gzip
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import benchmark as bench
from prepare import write_matrix
from topology import read_topology


class EndToEndTest(unittest.TestCase):
    def test_both_backends_and_saved_query_ids(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rng = np.random.default_rng(39)
            base = rng.integers(0, 256, size=(240, 16), dtype=np.uint8)
            queries = base[::40].copy()
            for name, values in [("base", base), ("queries", queries)]:
                write_matrix(values, root / (name + ".u8"))
            subprocess.run(
                [
                    str(ROOT / "build" / "ann"),
                    "build",
                    str(root / "base.u8"),
                    str(root / "graph.bin"),
                    "12",
                    "48",
                    "731",
                ],
                check=True,
                capture_output=True,
            )
            native = bench.NativeGraph(root, queries)
            audit = json.loads(
                subprocess.check_output(
                    [
                        str(ROOT / "build" / "ann"),
                        "inspect",
                        str(root / "base.u8"),
                        str(root / "graph.bin"),
                    ],
                    text=True,
                )
            )
            self.assertEqual(
                read_topology(root / "graph.bin"),
                {
                    k: audit[k]
                    for k in (
                        "rows",
                        "reachable_from_base_entry",
                        "reachable_via_layers",
                        "exact_tail_ids",
                        "base_edges",
                    )
                },
            )
            flat = bench.faiss.IndexFlatL2(16)
            flat.add(base.astype("float32"))
            reference = bench.FaissGraph(flat, queries, exact=True)
            order = np.arange(len(queries))
            truth = bench.observe(reference.bind({}), order, order[:1])
            measured = bench.observe(
                native.bind({"family": "ef", "budget": 240, "gap": 0}), order, order[:1]
            )
            self.assertTrue(np.array_equal(truth["found"], measured["found"]))
            self.assertTrue(np.all(measured["calls"] > 0))
            hits = np.full(len(order), bench.K)
            bench.save_records(
                root / "trace.csv.gz", order, measured, [measured["ns"]], hits, hits
            )
            with gzip.open(root / "trace.csv.gz", "rt") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([int(r["query_id"]) for r in rows], list(order))
            self.assertEqual(
                list(map(int, rows[0]["neighbor_ids"].split())), list(truth["found"][0])
            )
            native.close()
            native.close()
            with self.assertRaisesRegex(ValueError, "indexed dimension"):
                bench.NativeGraph(root, queries[:, :-1])
            with self.assertRaisesRegex(ValueError, "byte matrix"):
                bench.NativeGraph(root, queries.astype("float32"))
            strided = np.ascontiguousarray(queries[:, ::-1])[:, ::-1]
            self.assertFalse(strided.flags.c_contiguous)
            native = bench.NativeGraph(root, strided)
            measured = bench.observe(
                native.bind({"family": "ef", "budget": 240, "gap": 0}), order, order[:1]
            )
            self.assertTrue(np.array_equal(truth["found"], measured["found"]))
            native.close()
            with self.assertRaises(ValueError):
                write_matrix(
                    np.array([[1.5, 3.0]], dtype=np.float32), root / "invalid.u8"
                )

    def test_quota_and_unattainable_targets(self):
        rows = [
            {
                "family": "fixed",
                "budget": b,
                "gap": 0,
                "radius_recall": recall,
                "mean_distances": work,
                "p95_us": lat,
            }
            for b, recall, work, lat in [
                (12, 0.91, 60, 18),
                (24, 0.96, 110, 30),
                (48, 0.96, 110, 26),
            ]
        ]
        choices = bench.select(rows)
        self.assertEqual([r["budget"] for r in choices], [12, 48, 48])
        self.assertEqual(
            [r["validation_target_met"] for r in choices], [True, True, False]
        )


if __name__ == "__main__":
    unittest.main()
