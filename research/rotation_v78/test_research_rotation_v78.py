import unittest
import numpy as np
from research_rotation_v78 import replay, simulate, probabilities


def snapshot(key, f, y, s, dnp=False):
    return {'g': key, 'v': [[1, f, f+1, 25, y, s, dnp]]}


class RotationTest(unittest.TestCase):
    def test_budget_and_explicit_out(self):
        cond, expected, other = simulate([40]*9, [1]*8+[0], 4)
        self.assertTrue(np.isnan(cond[-1]))
        self.assertEqual(expected[-1], 0)
        np.testing.assert_allclose(cond[:8], 30)
        np.testing.assert_allclose(other, 0)
        self.assertAlmostEqual(expected.sum(), 240)

    def test_partial_and_empty_activity(self):
        for p in ([0, 0], [.2, .8]):
            c, m, o = simulate([12, 30], p, 10)
            self.assertAlmostEqual(m.sum()+o.mean(), 240)
            self.assertTrue((o >= 198).all())
            np.testing.assert_allclose(m, simulate([12, 30], p, 10)[1])

    def test_invalid_input(self):
        for m, p in [([49], [1]), ([np.nan], [1]), ([25], [2]), ([], [])]:
            with self.assertRaises(ValueError):
                simulate(m,p,1)

    def test_future_and_same_time_evidence_blocked(self):
        target = snapshot(2, 100, 26, 150)
        for s in (100, 101):
            first = snapshot(1, 20, None, s, True)
            self.assertEqual(list(replay([first,target]))[-1],list(replay([target]))[0])
        earlier = snapshot(1, 20, None, 99, True)
        self.assertLess(list(replay([earlier,target]))[-1][5], .8)

    def test_missing_is_not_dnp(self):
        missing = snapshot(1, 20, None, None)
        target = snapshot(2, 100, 26, 150)
        self.assertEqual(list(replay([missing,target]))[-1][5], .8)

    def test_conflict_and_duplicate(self):
        row = snapshot(1, 20, 10, 50)
        for data in ([row,row], [snapshot(1, 20, 10, 50, True)]):
            with self.assertRaises(ValueError):
                list(replay(data))
