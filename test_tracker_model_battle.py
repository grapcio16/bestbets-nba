"""Offline protocol and paired-evaluation tests."""
import unittest
import pandas as pd
from tracker_model_battle import (window_at, clean_forecast, validate_batch,
                                  compare_rows, MODELS, PROTOCOL)
NOW=pd.Timestamp("2026-12-15T17:00:00Z")


class BattleTests(unittest.TestCase):
    def test_windows_do_not_overlap(self):
        for hours,expected in [(30,"T24"),(24,"T24"),(18,None),(6,"T6"),
                               (3,None),(1.5,"T1"),(1,"T1"),(.25,None),(0,None)]:
            self.assertEqual(window_at(NOW+pd.Timedelta(hours=hours),NOW),expected)

    def test_invalid_probability_and_points_rejected(self):
        for values in [(100,110,60,60),(float("nan"),110,50,50),(20,110,50,50)]:
            with self.assertRaises(ValueError):
                clean_forecast(*values)

    def test_every_model_accounted_for(self):
        f={MODELS[0]:clean_forecast(110,100,60,40)}
        self.assertTrue(validate_batch(f,{m:"missing" for m in MODELS[1:]}))
        with self.assertRaises(ValueError):
            validate_batch(f,{})
        with self.assertRaises(ValueError):
            validate_batch(f,{m:"missing" for m in MODELS})

    def cohort(self):
        return {"protocol":PROTOCOL,"game_id":"123","horizon":"T6",
                "start_utc":NOW+pd.Timedelta(hours=5),"issued_at":NOW,
                "evidence_cutoff":NOW-pd.Timedelta(seconds=5),
                "actual_home":110,"actual_away":100,"missing":{},
                "forecasts":{m:clean_forecast(108,102,60,40) for m in MODELS}}

    def test_paired_metrics(self):
        result=compare_rows([self.cohort()])
        self.assertEqual(len(result),5)
        for row in result:
            self.assertEqual(row["n"],1)
            self.assertEqual(row["accuracy"],1)
            self.assertAlmostEqual(row["brier"],.16)
            self.assertEqual(row["team_mae"],2)
            self.assertEqual(row["total_mae"],0)
            self.assertEqual(row["margin_mae"],4)

    def test_incomplete_late_or_unsettled_excluded(self):
        for patch in ({"missing":{MODELS[-1]:"error"}},
                      {"issued_at":NOW+pd.Timedelta(hours=4)},
                      {"actual_home":None},{"actual_home":110.5},{"protocol":"different"},
                      {"evidence_cutoff":NOW+pd.Timedelta(seconds=1)}):
            self.assertEqual(compare_rows([dict(self.cohort(),**patch)]),[])

    def test_same_games_across_all_three_horizons(self):
        base=self.cohort()
        start=base["start_utc"]
        rows=[]
        for name,hours in (("T24",24),("T6",5),("T1",1)):
            at=start-pd.Timedelta(hours=hours)
            rows.append(dict(base,horizon=name,issued_at=at,
                             evidence_cutoff=at-pd.Timedelta(seconds=1)))
        rows.append(dict(base,game_id="456"))
        result=compare_rows(rows,matched_horizons=True)
        self.assertEqual(len(result),15)
        self.assertTrue(all(r["n"]==1 for r in result))
        self.assertEqual(compare_rows(rows[:-2],matched_horizons=True),[])
        rows[2]["actual_home"]=111
        self.assertEqual(compare_rows(rows,matched_horizons=True),[])

    def test_duplicate_cohort_rejected(self):
        with self.assertRaises(ValueError):
            compare_rows([self.cohort(),self.cohort()])
        with self.assertRaises(ValueError):
            compare_rows([self.cohort(),self.cohort()],matched_horizons=True)


if __name__=="__main__":
    unittest.main()
