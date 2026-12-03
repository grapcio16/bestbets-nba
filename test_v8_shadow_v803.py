"""Offline regression tests for V8.03; no external calls or DB writes."""
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd

from test_v8_shadow_engine import history
from v8_shadow.engine import FINAL_RESULT_DELAY, _feature_row, _ridge_fit, _time
from v8_shadow.engine_v803 import (
    VERSION, OPPONENT_VERSION, LEAD, _examples, _fit, _observed_history, _targets, _points,
    predict_v803, prepare_v803_predictor, prepare_v803_opponent_predictor,
)
from v8_shadow.opponent_context import opponent_feature_row


class V803Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = [dict(game, collected_utc=_time(game["start_utc"]) + FINAL_RESULT_DELAY)
                     for game in history()]
        cls.asof = _time(cls.games[-1]["start_utc"]) + pd.Timedelta(hours=10)
        cls.match = {"game_id": "401999999", "home": "T07", "away": "T02",
                     "start_utc": (cls.asof + pd.Timedelta(hours=5)).isoformat()}

    def test_factorized_targets_reconstruct_scores(self):
        game = self.games[0]
        np.testing.assert_allclose(_points(_targets(game)), [game["home_score"], game["away_score"]])

    def test_forecast_contract(self):
        result = predict_v803(self.games, self.match, self.asof, n=1000)
        self.assertEqual(result["status"], "shadow_only")
        self.assertEqual(result["model_id"], VERSION)
        self.assertEqual(result["evidence_policy"], "observed_boxscore_cutoff")
        self.assertNotEqual(result["scenario_home"], result["scenario_away"])
        self.assertAlmostEqual(result["home_win_probability_pct"] + result["away_win_probability_pct"], 100, places=1)
        self.assertTrue(75 <= result["expected_possessions"] <= 125)
        self.assertGreaterEqual(result["holdout_n"], 16)
        self.assertGreaterEqual(result["holdout_fit_n"], 40)
        for side in ("home", "away", "total"):
            low, middle, high = result[side + "_p10_p50_p90"]
            self.assertLess(low, middle)
            self.assertLess(middle, high)

    def test_opponent_block_keeps_baseline_vector_and_shared_pace(self):
        past = [game for game, _ in _observed_history(self.games, self.asof)]
        row = opponent_feature_row(self.match, past)["x"]
        np.testing.assert_array_equal(row[:-5], _feature_row(self.match, past)["x"])
        other_side = dict(self.match, home=self.match["away"], away=self.match["home"])
        mirrored = opponent_feature_row(other_side, past)["x"][-5:]
        np.testing.assert_allclose(mirrored, row[[-3, -2, -5, -4, -1]])
        self.assertGreater(np.linalg.norm(row[-5:]), 0)
        self.assertIsNone(opponent_feature_row(self.match, past[:1]))

    def test_individual_blocks_reproduce_the_joint_feature_values(self):
        past = [game for game, _ in _observed_history(self.games, self.asof)]
        combined = opponent_feature_row(self.match, past)["x"]
        np.testing.assert_array_equal(opponent_feature_row(self.match, past, pace=False)["x"], combined[:-1])
        np.testing.assert_array_equal(opponent_feature_row(self.match, past, strength=False)["x"],
                                      np.r_[combined[:-5], combined[-1]])

    def test_opponent_forecast_preserves_cutoff_and_excludes_late_labels(self):
        baseline = predict_v803(self.games, self.match, self.asof, n=500)
        candidate = prepare_v803_opponent_predictor(self.games, self.asof)(self.match, n=500)
        self.assertEqual(candidate["status"], "shadow_only")
        self.assertEqual(candidate["model_id"], OPPONENT_VERSION)
        for key in ("training_examples", "forecast_time_utc", "holdout_fit_n", "history_matches"):
            self.assertEqual(candidate[key], baseline[key])
        self.assertNotEqual(candidate["expected_possessions"], baseline["expected_possessions"])
        late = dict(self.games[-1], game_id="401999998", home_score=180, away_score=65,
                    collected_utc=self.asof + pd.Timedelta(seconds=1))
        self.assertEqual(prepare_v803_opponent_predictor(self.games + [late], self.asof)(self.match, n=500),
                         candidate)

    def test_frozen_clock_and_no_future_or_ongoing_result_leakage(self):
        baseline = predict_v803(self.games, self.match, self.asof, n=1000)
        self.assertEqual(baseline, predict_v803(self.games, self.match, self.asof, n=1000))
        for hours in (-1, 1):
            tip = self.asof + pd.Timedelta(hours=hours)
            injected = dict(self.games[-1], game_id="401999998",
                start_utc=tip.isoformat(), collected_utc=tip + pd.Timedelta(hours=2),
                home_score=180, away_score=65)
            self.assertEqual(baseline, predict_v803(self.games+[injected], self.match, self.asof, n=1000))

    def test_late_boxes_enter_features_only_after_collection(self):
        one, two, three = self.games[:3]
        late = dict(one, collected_utc=two["collected_utc"])
        history = _observed_history([late, two, three], self.asof)
        with patch("v8_shadow.engine_v803._feature_row", return_value=None) as features:
            _examples(history)
        self.assertEqual(features.call_args_list[1].args[1], [])
        self.assertEqual(features.call_args_list[2].args[1], [late, two])

    def test_missing_invalid_and_future_collection_times_are_excluded(self):
        baseline = _observed_history(self.games, self.asof)
        extra = dict(self.games[-1], game_id="401999998")
        for collected in (None, "invalid", "2026-11-01 12:00:00",
                          self.asof + pd.Timedelta(seconds=1),
                          _time(extra["start_utc"]) - pd.Timedelta(seconds=1)):
            with self.subTest(collected=collected):
                self.assertEqual(_observed_history(self.games + [dict(extra, collected_utc=collected)],
                                                  self.asof), baseline)

    def test_holdout_training_labels_are_purged(self):
        x, y, times = _examples(_observed_history(self.games, self.asof))
        _, _, report = _fit(x, y, times)
        holdout_start = times[-report["holdout_n"]][0] - LEAD
        late_index = 3
        times[late_index] = (times[late_index][0], holdout_start + pd.Timedelta(seconds=1))
        fit_indices = [i for i, (_, available_at) in enumerate(times[:-report["holdout_n"]])
                       if available_at <= holdout_start]
        with patch("v8_shadow.engine_v803._ridge_fit", wraps=_ridge_fit) as fit:
            _, _, purged = _fit(x, y, times)
        self.assertEqual(purged["holdout_fit_n"], report["holdout_fit_n"] - 1)
        np.testing.assert_array_equal(fit.call_args_list[0].args[0], x[fit_indices])
        np.testing.assert_array_equal(fit.call_args_list[0].args[1], y[fit_indices])
        self.assertGreater(report["holdout_pace_mae"], 0)

    def test_shared_fit_and_rescheduled_fixture_exclude_its_own_history(self):
        other = dict(self.match, game_id="401999998")
        rescheduled = dict(self.match, game_id=self.games[-1]["game_id"])
        forecasts = [predict_v803(self.games, game, self.asof, n=500)
                     for game in (self.match, other, rescheduled)]
        with patch("v8_shadow.engine_v803._fit", wraps=_fit) as fit:
            predict = prepare_v803_predictor(self.games, self.asof)
            self.assertEqual(predict(self.match, n=500), forecasts[0])
            self.assertEqual(predict(other, n=500), forecasts[1])
            self.assertEqual(fit.call_count, 1)
            self.assertEqual(predict(rescheduled, n=500), forecasts[2])
            self.assertEqual(fit.call_count, 2)
        self.assertEqual(forecasts[2]["history_matches"], forecasts[0]["history_matches"] - 1)

    def test_missing_evidence_and_late_cutoff(self):
        self.assertEqual(predict_v803([], self.match, self.asof, n=1000)["status"], "insufficient_evidence")
        with self.assertRaisesRegex(ValueError, "before tipoff"):
            predict_v803(self.games, self.match, _time(self.match["start_utc"])-pd.Timedelta(minutes=5), n=1000)


if __name__ == "__main__":
    unittest.main()
