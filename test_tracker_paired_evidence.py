"""Same-cycle capture and read-only cohort tests; no live provider or database."""
from unittest import TestCase
from unittest.mock import patch
import pandas as pd

import tracker_automation as tracker
from tracker_paired_evidence import PAIRED_MODEL_IDS, paired_cutoff_report
from admin_model_performance import build_model_report


def fixture(game_id="401900001"):
    return {"game_id": game_id, "away": "NYK", "home": "BOS",
            "start_utc": pd.Timestamp("2026-12-09T01:00:00Z"),
            "status_code": 1}


def frozen(game_id, model_id, **changes):
    return {**fixture(game_id), "model_id": model_id, "season": "2026-27",
            "forecast_time_utc": "2026-12-08T23:00:00Z",
            "settled_at_utc": "2026-12-09T04:00:00Z",
            "away_points": 111.0, "home_points": 116.0,
            "away_win_pct": 45.0, "home_win_pct": 55.0,
            "away_score": 108, "home_score": 112, **changes}


class CaptureTest(TestCase):
    def capture(self, *, enabled=False, missing=False, hours=2):
        upcoming = pd.DataFrame([fixture()])
        now = fixture()["start_utc"] - pd.Timedelta(hours=hours)
        mean = {"away": 111, "home": 116}
        models = [("auto_legacy_v72", lambda *_: mean),
                  ("auto_research_form_v74", lambda *_: None if missing else mean)]
        context = {"means": mean, "score_noise": {}, "context": {"v75_factors": {}}}

        def simulate(game, *_args, **_kwargs):
            return ({**game, "away_points": 111.0, "home_points": 116.0,
                     "home_win_pct": 55.0, "away_win_pct": 45.0,
                     "total_points": 227.0}, None, [116], [111])

        with (
            patch.object(tracker, "AUTO_MODELS", models),
            patch.object(tracker, "verified_history", return_value=pd.DataFrame()),
            patch.object(tracker, "completed_team_scores", return_value={}),
            patch.object(tracker, "simulation_inputs_v75", return_value=context),
            patch.object(tracker, "simulate_game", side_effect=simulate) as engine,
        ):
            quarters = []
            rows, _ = tracker.build_automatic_forecasts(
                upcoming, pd.DataFrame(), now, quarter_sink=quarters,
                include_paired_evidence=enabled)
            return rows, engine.call_count, quarters

    def test_flag_is_opt_in_and_does_not_duplicate_model_work(self):
        ordinary, old_calls, old_quarters = self.capture()
        expanded, new_calls, new_quarters = self.capture(enabled=True)
        self.assertEqual(len(ordinary), 3)
        self.assertEqual(len(expanded), 6)
        self.assertEqual(expanded[:3], ordinary)
        self.assertEqual(old_calls, new_calls)
        self.assertEqual(old_quarters, new_quarters)
        for original, copy in zip(ordinary, expanded[3:]):
            self.assertEqual(copy, {**original, "model_id": PAIRED_MODEL_IDS[original["model_id"]]})

    def test_partial_or_early_cycle_does_not_archive_paired_rows(self):
        for kwargs in ({"missing": True}, {"hours": 24}):
            with self.subTest(kwargs=kwargs):
                rows, _, _ = self.capture(enabled=True, **kwargs)
                self.assertFalse(any(row["model_id"] in PAIRED_MODEL_IDS.values() for row in rows))


class ReportTest(TestCase):
    def triplet(self, game_id):
        return [frozen(game_id, model) for model in PAIRED_MODEL_IDS.values()]

    def test_only_complete_identical_capture_and_fixture_is_counted(self):
        good = self.triplet("401900001")
        mixed = self.triplet("401900002")
        mixed[0]["forecast_time_utc"] = "2026-12-08T22:59:59Z"
        inconsistent = self.triplet("401900003")
        inconsistent[1]["home_score"] = 115
        late = self.triplet("401900004")
        for row in late:
            row["forecast_time_utc"] = "2026-12-09T00:55:00Z"
        partial = self.triplet("401900005")[:-1]
        invalid = self.triplet("401900006")
        invalid[0]["home_win_pct"] = 160
        ordinary = [frozen("401900001", model) for model in PAIRED_MODEL_IDS]
        report = paired_cutoff_report(pd.DataFrame(good+mixed+inconsistent+late+partial+invalid+ordinary))
        self.assertEqual(report["games"], 1)
        self.assertEqual(report["rejected_games"], 5)
        self.assertEqual({m["id"] for m in report["models"]}, set(PAIRED_MODEL_IDS))
        self.assertTrue(all(m["metrics"]["games"] == 1 for m in report["models"]))

    def test_admin_existing_cards_keep_only_ordinary_forecasts(self):
        ordinary = [frozen("401900001", model) for model in PAIRED_MODEL_IDS]
        report = build_model_report(pd.DataFrame(ordinary+self.triplet("401900001")), season="2026-27")
        self.assertEqual({m["id"] for m in report["models"]}, set(PAIRED_MODEL_IDS))
        self.assertTrue(all(m["snapshots"] == 1 for m in report["models"]))
        self.assertEqual(report["paired_cutoff_evidence"]["games"], 1)
        self.assertEqual(report["paired_comparison"]["games"], 1)
