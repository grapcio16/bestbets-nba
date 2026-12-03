import unittest
from unittest.mock import Mock, patch

import pandas as pd

from v8_shadow.captured_backtest import replay_opponent_components, replay_pair
from v8_shadow.engine import VERSION as BASELINE
from v8_shadow.engine_v803 import OPPONENT_VERSION, PACE_VERSION, STRENGTH_VERSION, VERSION as CANDIDATE


TIP = pd.Timestamp("2026-11-27T23:00Z")
ASOF = TIP - pd.Timedelta(hours=1)
EVALUATION = TIP + pd.Timedelta(hours=6)
FIXTURE = {"game_id": "401000001", "home": "UTA", "away": "PHX", "start_utc": TIP}
CASE = {"fixture": FIXTURE, "asof": ASOF, "captured_at": ASOF - pd.Timedelta(minutes=5)}


def box(fixture, collected):
    return {**fixture, "collected_utc": collected, "home_score": 118, "away_score": 110,
            "home_poss": 99, "away_poss": 100}


def prediction(model):
    return {"status": "shadow_only", "model_id": model, "mean_home": 116, "mean_away": 111,
            "home_win_probability_pct": 65, "scenario_home": 118, "scenario_away": 110,
            "expected_possessions": 100, "expected_home_points_per_100": 117,
            "expected_away_points_per_100": 112}


class CapturedBacktestTests(unittest.TestCase):
    def setUp(self):
        baseline = patch("v8_shadow.captured_backtest.predict_v8", return_value=prediction(BASELINE))
        self.candidate = Mock(return_value=prediction(CANDIDATE))
        prepare = patch("v8_shadow.captured_backtest.prepare_v803_predictor",
                        return_value=self.candidate)
        self.baseline = baseline.start()
        self.prepare = prepare.start()
        self.addCleanup(baseline.stop)
        self.addCleanup(prepare.stop)

    def test_models_share_the_same_inputs_available_at_the_forecast_cutoff(self):
        older = dict(FIXTURE, game_id="401000002", start_utc=TIP - pd.Timedelta(days=3))
        timely = box(older, ASOF)
        late = box(dict(older, game_id="401000003"), ASOF + pd.Timedelta(seconds=1))
        actual = box(FIXTURE, TIP + pd.Timedelta(hours=5))
        result = replay_pair(cases=[CASE], boxscores=[actual, late, timely], evaluation_asof=EVALUATION)

        self.baseline.assert_called_once_with(
            (timely,), FIXTURE, asof=ASOF, n=5000, respect_collection_time=True)
        self.prepare.assert_called_once_with((timely,), ASOF)
        self.candidate.assert_called_once_with(FIXTURE, n=5000)
        self.assertEqual(result["mode"], "captured_replay")
        self.assertEqual(result["coverage"][0]["settlement"], "paired_final")
        self.assertEqual(result["comparison"]["same_game_n"], 1)

    def test_opponent_ablation_compares_v803_predictions_with_shared_inputs(self):
        older = dict(FIXTURE, game_id="401000002", start_utc=TIP - pd.Timedelta(days=3))
        timely = box(older, ASOF)
        late = box(dict(older, game_id="401000003"), ASOF + pd.Timedelta(seconds=1))
        opponent = Mock(return_value=prediction(OPPONENT_VERSION))
        with patch("v8_shadow.captured_backtest.prepare_v803_opponent_predictor", return_value=opponent) as prepare:
            result = replay_pair(cases=[CASE], boxscores=[timely, late, box(FIXTURE, EVALUATION)],
                                 evaluation_asof=EVALUATION, opponent_ablation=True)
        prepare.assert_called_once_with((timely,), ASOF)
        self.prepare.assert_called_once_with((timely,), ASOF)
        self.baseline.assert_not_called()
        self.assertEqual(result["mode"], "captured_opponent_ablation")
        self.assertEqual(result["comparison"]["same_game_n"], 1)

    def test_component_ablation_keeps_missing_cases_and_one_common_denominator(self):
        second = dict(FIXTURE, game_id="401000009")
        other_case = dict(CASE, fixture=second)
        finals = [box(f, EVALUATION) for f in (FIXTURE, second)]
        older = dict(FIXTURE, game_id="401000002", start_utc=TIP - pd.Timedelta(days=3))
        timely = box(older, ASOF)
        late = box(dict(older, game_id="401000003"), ASOF + pd.Timedelta(seconds=1))
        pace = Mock(side_effect=[prediction(PACE_VERSION), {"status": "model_rejected_evidence"}])
        names = "v8_shadow.captured_backtest.prepare_v803_"
        opponent = Mock(return_value=prediction(OPPONENT_VERSION))
        strength = Mock(return_value=prediction(STRENGTH_VERSION))
        with (patch(names + "opponent_predictor", return_value=opponent) as prepare_opponent,
              patch(names + "strength_predictor", return_value=strength) as prepare_strength,
              patch(names + "pace_predictor", return_value=pace) as prepare_pace):
            result = replay_opponent_components(cases=[CASE, other_case], boxscores=[timely, late, *finals],
                                                evaluation_asof=EVALUATION)
        for prepare in (self.prepare, prepare_opponent, prepare_strength, prepare_pace):
            prepare.assert_called_once_with((timely,), ASOF)
        self.assertEqual(result["cases_n"], 2)
        self.assertEqual(result["common_n"], 1)
        self.assertEqual(set(result["model_metrics"]), {CANDIDATE, OPPONENT_VERSION, STRENGTH_VERSION, PACE_VERSION})
        self.assertEqual(len(result["comparisons"]), 6)
        self.assertTrue(all(pair["same_game_n"] == 1 for pair in result["comparisons"]))
        self.assertEqual(result["model_metrics"][PACE_VERSION]["pace_mae"], 0.5)
        self.assertEqual(result["model_metrics"][PACE_VERSION]["home_efficiency_mae"], 1.593)
        self.assertEqual(result["coverage"][1]["settlement"], "missing_common_forecast")
        self.assertEqual(result["coverage"][1]["models"][PACE_VERSION]["status"], "model_rejected_evidence")

    def test_only_matched_available_final_can_score_a_pair(self):
        actual = box(FIXTURE, EVALUATION + pd.Timedelta(seconds=1))
        result = replay_pair(cases=[CASE], boxscores=[actual], evaluation_asof=EVALUATION)
        self.assertEqual(result["coverage"][0]["settlement"], "final_unavailable_at_evaluation")
        self.assertIsNone(result["comparison"])

        actual = box(dict(FIXTURE, away="DEN"), EVALUATION)
        result = replay_pair(cases=[CASE], boxscores=[actual], evaluation_asof=EVALUATION)
        self.assertEqual(result["coverage"][0]["settlement"], "final_identity_or_score_mismatch")
        self.assertIsNone(result["comparison"])

    def test_reuses_candidate_only_at_identical_cutoffs(self):
        same_cutoff = dict(CASE, fixture=dict(FIXTURE, game_id="401000010"))
        later_cutoff = ASOF + pd.Timedelta(minutes=1)
        later_case = dict(CASE, asof=later_cutoff, fixture=dict(FIXTURE, game_id="401000011"))
        old_fixture = dict(FIXTURE, game_id="401000012", start_utc=TIP - pd.Timedelta(days=1))
        later_boxscore = box(old_fixture, later_cutoff)

        replay_pair(cases=[later_case, CASE, same_cutoff], boxscores=[later_boxscore],
                    evaluation_asof=EVALUATION)

        self.assertEqual([call.args for call in self.prepare.call_args_list],
                         [((), ASOF), ((later_boxscore,), later_cutoff)])
        self.assertEqual(self.candidate.call_count, 3)

    def test_no_score_whether_one_model_abstains_or_rejects_evidence(self):
        actual = box(FIXTURE, EVALUATION)
        self.candidate.return_value = {"status": "insufficient_evidence", "training_examples": 14}
        result = replay_pair(cases=[CASE], boxscores=[actual], evaluation_asof=EVALUATION)
        self.assertEqual(result["coverage"][0]["candidate_status"], "insufficient_evidence")
        self.assertEqual(result["coverage"][0]["candidate_training_examples"], 14)
        self.assertEqual(result["coverage"][0]["settlement"], "missing_paired_forecast")
        self.assertEqual(result["coverage"][0]["final_status"], "verified_final")
        self.assertIsNone(result["comparison"])

        self.candidate.side_effect = ValueError("bad evidence")
        result = replay_pair(cases=[CASE], boxscores=[actual], evaluation_asof=EVALUATION)
        self.assertEqual(result["coverage"][0]["candidate_status"], "model_rejected_evidence")
        self.assertIsNone(result["comparison"])

    def test_duplicate_or_late_fixtures_are_rejected_before_forecasting(self):
        for cases, reason in (([CASE, CASE], "one predeclared capture"),
                              ([dict(CASE, captured_at=TIP)], "invalid pregame capture")):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                replay_pair(cases=cases, boxscores=[], evaluation_asof=EVALUATION)
        self.baseline.assert_not_called()
        self.prepare.assert_not_called()
        self.candidate.assert_not_called()
