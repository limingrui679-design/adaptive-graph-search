import unittest

from comparisons.query_tradeoff import compare


class PairedQueryTests(unittest.TestCase):
    def test_all_nine_outcomes_have_the_correct_orientation(self):
        baseline = {}
        adaptive = {}
        expected = [[0] * 3 for _ in range(3)]
        for i in range(3):
            for j in range(3):
                for n in range(3 * i + j + 1):
                    key = (i, j, n)
                    baseline[key] = (5, 10)
                    adaptive[key] = (4 + i, 9 + j)
                    expected[i][j] += 1
        self.assertEqual(compare(adaptive, baseline)["counts"], expected)
        baseline.pop((0, 0, 0))
        with self.assertRaisesRegex(ValueError, "different holdout queries"):
            compare(adaptive, baseline)
