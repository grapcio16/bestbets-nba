import unittest
import numpy as np
from points_replay import candidates, replay

class ReplayTests(unittest.TestCase):
    def test_budget(self):
        for p,m in [([10,12,8],[10,25,30]),([0,5],[5,15])]:
            result=candidates(p,m)
            for k,v in result.items():
                self.assertAlmostEqual(sum(v),sum(p)+(3 if k in ('pool3','both') else 0))
                self.assertTrue((v>=0).all())

    def test_permutation(self):
        a=candidates([10,12,8],[10,25,30])
        b=candidates([8,12,10],[30,25,10])
        for k in a:
            np.testing.assert_allclose(a[k],b[k][::-1])

    def test_unknown_and_dnp_are_not_graded_or_removed_from_budget(self):
        first=[1,10,20,25,27,30,False,11,0,9]
        other=[2,10,20,10,None,None,False,6,None,9]
        def run():
            return list(replay([{'g':1,'v':[first,other]}]))
        before=run()
        self.assertEqual(len(before),1)
        self.assertAlmostEqual(before[0][-1]['pool3'],11+33/17)
        other[5:7]=[35,True]
        self.assertEqual(before,run())
        first[8]=42
        self.assertEqual(before[0][-1],run()[0][-1])

    def test_invalid_grade_or_time(self):
        for f,dnp in [(20,False),(10,True)]:
            with self.assertRaises(ValueError):
                list(replay([{'g':1,'v':[[1,f,20,25,27,30,dnp,11,10,9]]}]))

    def test_duplicate(self):
        row=[1,10,20,25,27,30,False,11,10,9]
        with self.assertRaises(ValueError):
            list(replay([{'g':1,'v':[row,row]}]))

    def test_invalid_inputs(self):
        for p,m in [([0],[20]),([10],[np.nan]),([np.inf],[20]),([3,5],[2])]:
            with self.assertRaises(ValueError):
                candidates(p,m)
