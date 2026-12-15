"""Unit tests for stage isolation; no network or database credentials."""
import unittest
from tracker_pipeline import execute_pipeline


class PipelineIsolationTests(unittest.TestCase):
    def run_case(self, failures=(), schedule=True):
        calls = []
        def stage(name, value):
            def call(*args):
                calls.append(name)
                if name in failures:
                    raise RuntimeError("private connection detail")
                return value
            return call
        report = execute_pipeline(
            season="2026-27", checked_at="2026-12-15T17:00:00Z",
            schedule_available=schedule,
            team_forecast=stage("team_forecast", {"new_pregame_snapshots": 4}),
            player_forecast=stage("player_forecast", {"new_player_snapshots": 12}),
            quarter_forecast=stage("quarter_forecast", {"new_quarter_rows": 16}),
            team_settlement=stage("team_settlement", 3),
            player_settlement=stage("player_settlement", 8),
            quarter_settlement=stage("quarter_settlement", 12),
            heartbeat=stage("heartbeat", {"recorded": True}),
        )
        return report, calls

    def test_forecast_priority(self):
        report, calls = self.run_case()
        self.assertEqual(calls, ["team_forecast", "player_forecast", "quarter_forecast",
                                 "team_settlement", "player_settlement",
                                 "quarter_settlement", "heartbeat"])
        self.assertEqual(report["pipeline_status"], "complete")
        self.assertEqual(report["player_tracking"]["player_rows_settled"], 8)

    def test_player_failure_does_not_block_quarters(self):
        report, calls = self.run_case(("player_forecast",))
        self.assertIn("quarter_forecast", calls)
        self.assertEqual(report["quarter_tracking"]["new_quarter_rows"], 16)
        self.assertEqual(report["player_tracking"]["player_rows_settled"], 8)
        self.assertEqual(report["pipeline_status"], "partial")

    def test_team_failure_blocks_dependent_quarters_only(self):
        report, calls = self.run_case(("team_forecast",))
        self.assertNotIn("quarter_forecast", calls)
        self.assertIn("player_forecast", calls)
        self.assertIn("quarter_settlement", calls)
        self.assertEqual(report["pipeline_stages"]["quarter_forecast"]["reason"],
                         "parent_team_forecast_failed")

    def test_settlement_failure_preserves_forecast_counters(self):
        report, calls = self.run_case(("player_settlement", "team_settlement"))
        self.assertEqual(report["player_tracking"]["new_player_snapshots"], 12)
        self.assertEqual(report["new_pregame_snapshots"], 4)
        self.assertNotIn("player_rows_settled", report["player_tracking"])
        self.assertEqual(report["player_tracking"]["status"], "temporarily_unavailable")
        self.assertIn("quarter_settlement", calls)
        self.assertNotIn("private connection detail", str(report))

    def test_missing_schedule_still_settles(self):
        report, calls = self.run_case(schedule=False)
        self.assertEqual(calls, ["team_settlement", "player_settlement",
                                 "quarter_settlement", "heartbeat"])
        self.assertEqual(report["pipeline_status"], "partial")

    def test_heartbeat_failure_is_partial(self):
        report, calls = self.run_case(("heartbeat",))
        self.assertEqual(report["pipeline_status"], "partial")
        self.assertEqual(report["monitoring"], {"recorded": False})

    def test_every_callback_failure_is_reported(self):
        report, calls = self.run_case(("team_forecast", "player_forecast",
                                       "team_settlement", "player_settlement",
                                       "quarter_settlement", "heartbeat"))
        self.assertEqual(report["pipeline_status"], "partial")
        self.assertEqual(sum(v["status"] == "failed" for v in
                             report["pipeline_stages"].values()), 6)


if __name__ == "__main__":
    unittest.main()
