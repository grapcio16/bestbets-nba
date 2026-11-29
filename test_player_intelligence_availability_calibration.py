import unittest
import pandas as pd
from player_intelligence.availability_calibration import (
    calibrate_availability, evaluate_availability_calibration,
)

NOW=pd.Timestamp("2026-11-27T12:00:00Z")

def observation(i):
    tip=NOW-pd.Timedelta(days=i+1)
    return {"game_id":f"nba:00226{i:05d}","player_id":"nba:100",
            "evidence_mode":"prospective","verified":True,"status":"questionable",
            "start_utc":tip,"forecast_asof":tip-pd.Timedelta(hours=1),
            "published_at":tip-pd.Timedelta(hours=2),"captured_at":tip-pd.Timedelta(hours=1),
            "final_observed_at":tip+pd.Timedelta(hours=5),"played":i%2==0}

class AvailabilityCalibrationTests(unittest.TestCase):
    def test_insufficient_samples_have_no_probability(self):
        result=calibrate_availability(observations=[observation(i) for i in range(49)],asof=NOW)
        self.assertIsNone(result["groups"]["questionable"]["historical_play_rate"])
        self.assertFalse(result["apply_to_live_model"])

    def test_descriptive_frequency_requires_sample_and_games(self):
        result=calibrate_availability(observations=[observation(i) for i in range(50)],asof=NOW)
        q=result["groups"]["questionable"]
        self.assertEqual(q["historical_play_rate"],.5)
        self.assertEqual(q["distinct_games"],50)
        self.assertLess(q["wilson_95_descriptive"][0],.5)
        self.assertGreater(q["wilson_95_descriptive"][1],.5)
        self.assertFalse(result["apply_to_live_model"])

    def test_replay_future_and_unknown_rejected(self):
        rows=[dict(observation(0),evidence_mode="captured_replay"),
              dict(observation(1),final_observed_at=NOW+pd.Timedelta(seconds=1)),
              dict(observation(2),status="unknown")]
        result=calibrate_availability(observations=rows,asof=NOW)
        self.assertEqual(sum(result["rejected"].values()),3)
        self.assertEqual(result["groups"]["questionable"]["n"],0)

    def test_duplicate_not_counted_twice(self):
        with self.assertRaisesRegex(ValueError,"duplicate"):
            calibrate_availability(observations=[observation(0),observation(0)],asof=NOW)

    def test_holdout_compares_same_players_using_only_settled_training(self):
        split=NOW-pd.Timedelta(days=6)
        training=[dict(observation(i), status="questionable", played=i%5==0)
                  for i in range(10,60)]
        training += [dict(observation(i), status="probable", played=i%5!=0)
                     for i in range(60,110)]
        holdout=[dict(observation(i), status="questionable" if i<2 else "probable",
                      played=i>=2) for i in range(4)]
        unsupported=dict(observation(4),status="doubtful")
        before_split_forecast=observation(5)  # Tipoff is at the split.
        late_label=dict(observation(6),final_observed_at=split+pd.Timedelta(hours=1),played=True)
        future_label=dict(observation(7),final_observed_at=NOW+pd.Timedelta(seconds=1))

        report=evaluate_availability_calibration(
            observations=training+holdout+[unsupported,before_split_forecast,late_label,future_label],
            train_before=split,asof=NOW)
        self.assertEqual(report["training_n"],100)
        self.assertEqual(report["training_outcomes_after_split"],1)
        self.assertEqual(report["holdout_forecasts_before_split"],1)
        self.assertEqual(report["holdout_n"],5)
        self.assertEqual(report["paired_n"],4)
        self.assertEqual(report["holdout_groups"]["doubtful"]["scored_n"],0)
        self.assertIsNone(report["holdout_groups"]["doubtful"]["predicted_rate"])
        self.assertAlmostEqual(report["status_brier"],.04)
        self.assertAlmostEqual(report["pooled_brier"],.25)
        self.assertEqual(report["rejected"],{"invalid_or_unavailable_clock":1})
        self.assertFalse(report["apply_to_live_model"])

    def test_holdout_reports_no_scores_without_sufficient_training(self):
        split=NOW-pd.Timedelta(days=2)
        report=evaluate_availability_calibration(observations=[observation(0),observation(3)],
                                                  train_before=split,asof=NOW)
        self.assertEqual(report["paired_n"],0)
        self.assertIsNone(report["status_brier"])
        self.assertIsNone(report["pooled_brier"])

    def test_conflicting_tipoff_cannot_split_same_game(self):
        other=dict(observation(1),game_id=observation(0)["game_id"],player_id="nba:200")
        with self.assertRaisesRegex(ValueError,"conflicting tipoff"):
            evaluate_availability_calibration(observations=[observation(0),other],
                                               train_before=NOW-pd.Timedelta(days=1),asof=NOW)

if __name__=="__main__":
    unittest.main()
