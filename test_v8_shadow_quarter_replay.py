"""The V8 adapter preserves joint parent draws and uses pregame evidence only."""

import unittest

import numpy as np
import pandas as pd

from test_v8_shadow_engine import history
from v8_shadow.engine import FINAL_RESULT_DELAY, _time, predict_v8
from v8_shadow.engine_v803 import predict_v803
from v8_shadow.quarter_replay import V802, V803, replay_v8_quarters


class V8QuarterReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = [dict(row, collected_utc=_time(row["start_utc"]) + FINAL_RESULT_DELAY)
                     for row in history()]
        cutoff = _time(cls.games[-1]["start_utc"]) + pd.Timedelta(hours=10)
        fixture = {"game_id": "401999999", "home": "T07", "away": "T02",
                   "start_utc": cutoff + pd.Timedelta(hours=5)}
        quarters = []
        for row in cls.games:
            item = {**row, "status_code": 3}
            for side in ("home", "away"):
                score = row[f"{side}_score"]
                item.update({f"{side}_q{i}": value for i, value in enumerate(
                    (26, 27, 27, score - 80), start=1)})
            quarters.append(item)
        cls.args = {"games": cls.games, "quarter_history": pd.DataFrame(quarters),
                    "fixture": fixture, "asof": cutoff}

    def test_forecast_is_unchanged_and_all_quarters_plus_ot_match_final_draws(self):
        fixture, cutoff = self.args["fixture"], self.args["asof"]
        versions = ((V802, "auto_q_v802_regulation_shadow_v1",
                     predict_v8(self.games, fixture, cutoff, respect_collection_time=True)),
                    (V803, "auto_q_v803_regulation_shadow_v1", predict_v803(self.games, fixture, cutoff)))
        for version, quarter_id, baseline in versions:
            with self.subTest(model=version):
                result = replay_v8_quarters(model_id=version, **self.args)
                self.assertEqual(result["status"], "shadow_only")
                self.assertEqual(result["parent"], baseline)
                quarter = result["quarters"]
                self.assertEqual(quarter["model_id"], quarter_id)
                self.assertEqual(quarter["cutoff_utc"], baseline["forecast_time_utc"])
                self.assertEqual(quarter["game_id"], baseline["game_id"])
                regulation = np.column_stack((quarter["home_quarters"].sum(axis=1),
                                              quarter["away_quarters"].sum(axis=1)))
                overtime = result["overtime_periods"] > 0
                self.assertEqual(int(overtime.sum()), baseline["overtime_trajectory_count"])
                np.testing.assert_array_equal(overtime, regulation[:, 0] == regulation[:, 1])
                np.testing.assert_array_equal(regulation + quarter["overtime_points"], result["final_draws"])

    def test_parent_and_quarter_abstentions_are_distinct(self):
        no_parent = replay_v8_quarters(model_id=V802, **{**self.args, "games": []})
        self.assertEqual(no_parent["status"], "parent_unavailable")
        late = self.args["asof"] + pd.Timedelta(seconds=1)
        late_history = self.args["quarter_history"].assign(collected_utc=late)
        result = replay_v8_quarters(model_id=V803, **{**self.args, "quarter_history": late_history})
        self.assertEqual(result["status"], "quarter_evidence_unavailable")
        self.assertEqual(result["parent"]["status"], "shadow_only")
        self.assertNotIn("quarters", result)

    def test_unzoned_cutoff_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            replay_v8_quarters(model_id=V802, **{**self.args, "asof": "2026-11-01 12:00"})
