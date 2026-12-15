"""Offline worker wiring tests: no network or production database access."""
import os
import unittest
from contextlib import ExitStack
from unittest.mock import patch

import pandas as pd

from tracker_automation import run_scheduled_job


class ScheduledPipelineTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.stack = stack
        self.env = stack.enter_context(patch.dict(os.environ, {
            "HOOPZARO_ISOLATED_PIPELINE_ENABLED": "1",
            "HOOPZARO_FINAL_CACHE_ENABLED": "0",
            "HOOPZARO_PLAYER_RETRY_ENABLED": "0",
            "HOOPZARO_MODEL_BATTLE_ENABLED": "0",
        }))
        now = pd.Timestamp.now(tz="UTC")
        self.final = pd.DataFrame([{
            "game_id":"401001234", "start_utc":now-pd.Timedelta(hours=8),
            "home":"BOS", "away":"NYK", "home_score":110, "away_score":100,
            "status_code":3,
        }])
        self.schedule = pd.DataFrame([{
            "game_id":"401001235", "start_utc":now+pd.Timedelta(hours=3),
            "home":"BOS", "away":"NYK", "status_code":1,
        }])
        def mock(path, **kwargs):
            return stack.enter_context(patch(path, **kwargs))
        mock("tracker_storage.tracker_backend",return_value={
            "remote":True, "url":"unused", "label":"test"})
        mock("simulation_sources.historical_espn_results",
             return_value=(self.final, []))
        self.schedule_read = mock("sources.espn_schedule",
                                  return_value=(self.schedule, {"stale":False}))
        self.team = mock("tracker_automation.run_cycle",
                         return_value={"new_pregame_snapshots":4,
                                       "matched_forecast_rows_settled":0})
        self.player = mock("tracker_automation.run_player_cycle",
                           return_value={"new_player_snapshots":12,
                                         "player_rows_settled":0})
        self.quarter = mock("tracker_automation.run_quarter_cycle",
                            return_value={"new_quarter_rows":16,
                                          "quarter_rows_settled":0})
        self.team_settle = mock("tracker_storage.settle", return_value=3)
        self.player_settle = mock("tracker_storage.settle_players", return_value=8)
        self.quarter_settle = mock("tracker_storage.settle_quarters", return_value=12)
        self.heartbeat = mock("tracker_storage.record_tracker_run",
                              return_value={"recorded":True})

    def test_isolated_wiring_and_counters(self):
        result = run_scheduled_job()
        self.assertIsNone(self.team.call_args.kwargs["settle_results"])
        self.assertIsNone(self.player.call_args.kwargs["settle_player_results"])
        self.assertIsNone(self.quarter.call_args.kwargs["settle_quarter_results"])
        self.assertIs(self.team.call_args.kwargs["quarter_sink"],
                      self.quarter.call_args.kwargs["parent_scenarios"])
        self.assertEqual(result["pipeline_status"],"complete")
        self.assertEqual(result["matched_forecast_rows_settled"],3)
        self.assertEqual(result["player_tracking"]["player_rows_settled"],8)
        self.assertEqual(result["quarter_tracking"]["quarter_rows_settled"],12)

    def test_stale_schedule_settles_without_forecasts(self):
        self.schedule_read.return_value=(self.schedule, {"stale":True})
        result = run_scheduled_job()
        for worker in (self.team,self.player,self.quarter):
            worker.assert_not_called()
        for worker in (self.team_settle,self.player_settle,self.quarter_settle):
            worker.assert_called_once()
        self.heartbeat.assert_called_once()
        self.assertEqual(result["pipeline_status"],"partial")

    def test_schedule_exception_settles_without_forecasts(self):
        self.schedule_read.side_effect=RuntimeError("source unavailable")
        result = run_scheduled_job()
        self.team.assert_not_called()
        self.team_settle.assert_called_once()
        self.assertEqual(result["pipeline_status"],"partial")

    def test_default_flag_retains_legacy_mode(self):
        self.env["HOOPZARO_ISOLATED_PIPELINE_ENABLED"]="0"
        result = run_scheduled_job()
        self.assertNotIn("pipeline_status",result)
        self.assertTrue(callable(self.team.call_args.kwargs["settle_results"]))
        self.assertTrue(callable(self.player.call_args.kwargs["settle_player_results"]))
        self.assertTrue(callable(self.quarter.call_args.kwargs["settle_quarter_results"]))
        self.team_settle.assert_not_called()
        self.heartbeat.assert_called_once()


if __name__=="__main__":
    unittest.main()
