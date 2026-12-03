import unittest

from comparisons.stopping_cost import compare


def result(depth, calls, hits, ids):
    return dict(
        expansions=depth, distance_calls=calls, radius_hits=hits, neighbor_ids=ids
    )


class StoppingCostTest(unittest.TestCase):
    def test_id_replacement_without_radius_gain_and_full_depth(self):
        early = {1: result(24, 400, 9, "a"), 2: result(192, 3000, 10, "b")}
        full = {1: result(192, 2300, 9, "c"), 2: early[2]}
        summary = next(compare(early, full))
        self.assertEqual(summary, ("all", 2, 0, 1, 0, "0.00000", 1900, "950.0000"))
        with self.assertRaisesRegex(ValueError, "invalid continuation"):
            list(compare({1: result(192, 400, 9, "a")}, {1: full[1]}))
