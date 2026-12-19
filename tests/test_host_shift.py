"""Compare the boundary search to every displacement in small timing panels."""

import itertools
import unittest

from comparisons.host_shift import margin


class DeadlineTests(unittest.TestCase):
    def test_exhaustive(self):
        panels = [(), (3,), (5,), (5.5,), (6,), (2, 5), (4.5, 6), (1, 3, 5), (7, 8)]
        for a, b in itertools.product(panels, repeat=2):

            def delta(x, y):
                return sum(t <= 5 for t in x) - sum(t <= 5 for t in y)

            if delta(a, b) < 0:
                a, b = b, a
            for e in range(6):
                variations = itertools.product([-e, e], repeat=len(a) + len(b))
                changes = []
                for v in variations:
                    t = [x + y for x, y in zip(a + b, v, strict=True)]
                    changes.append(delta(t[: len(a)], t[len(a) :]))
                if min(changes) <= 0:
                    r = margin(a, b, 5)
                    self.assertEqual(r["first_nonstrict_ns"], e)
                    self.assertEqual(r["at"], min(changes))
                    break
            else:
                self.fail("no boundary found")
