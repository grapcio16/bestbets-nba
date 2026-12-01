"""Synthetic, offline checks for the MAP-01 archive comparison."""
from datetime import datetime, timedelta, timezone
import json
import unittest

from test_v8_shadow_evaluation import v7, v8
from v8_shadow.map01_audit import evaluate_map01


LEFT = "auto_legacy_v72"
RIGHT = "v8_possessions_shadow_v02"
CUTOFF = "2026-11-25T15:00:00Z"
ASOF = "2026-11-26T05:00:00Z"


def left(**fields):
    return v7(LEFT, **({"evidence_cutoff": CUTOFF, "snapshot_sha256": "a" * 64} | fields))


def right(**fields):
    return v8(RIGHT, **({"evidence_cutoff": CUTOFF, "snapshot_sha256": "a" * 64} | fields))


def audit(rows_v7, rows_v8, **options):
    return evaluate_map01(v7_rows=rows_v7, v8_rows=rows_v8, models=(LEFT, RIGHT),
                          asof=ASOF, **options)


class MAP01AuditTest(unittest.TestCase):
    def test_keeps_fixture_overlap_distinct_from_shared_evidence(self):
        result = audit(
            [left(), left(game_id="401909318"), left(game_id="401909319"),
             left(game_id="401909320"), left(game_id="401909321"), left(game_id="401909323")],
            [right(evidence_cutoff="2026-11-25T10:00:00-05:00"),
             right(game_id="401909318", evidence_cutoff=None),
             right(game_id="401909319", evidence_cutoff="2026-11-25T15:01:00Z"),
             right(game_id="401909320", snapshot_sha256="b" * 64),
             right(game_id="401909321", actual_home=122),
             right(game_id="401909322"), right(game_id="401909323", snapshot_sha256=None)],
        )
        self.assertEqual(result["fixture_union_n"], 7)
        self.assertEqual(result["common_fixture"]["n"], 5)
        self.assertEqual(result["same_cutoff_and_snapshot"]["n"], 1)
        self.assertEqual(result["excluded_from_shared_evidence"], {
            "missing_model": 1, "fixture_or_final_mismatch": 1, "missing_cutoff": 1,
            "different_cutoff": 1, "missing_snapshot": 1, "different_snapshot": 1,
        })
        self.assertEqual(result["same_cutoff_and_snapshot"]["metrics_by_model"][LEFT]["archive_lead_hours"]["mean"], 6.0)
        self.assertEqual(result["same_cutoff_and_snapshot"]["metrics_by_model"][RIGHT]["margin_mae"], 7.0)
        self.assertGreater(result["same_cutoff_and_snapshot"]["metrics_by_model"][RIGHT]["log_loss"], 0)
        json.dumps(result, allow_nan=False)

    def test_no_implicit_cutoff_and_rejects_late_or_conflicting_metadata(self):
        result = audit(
            [left(evidence_cutoff=None)],
            [right(), right(game_id="401909318", evidence_cutoff="2026-11-25T20:00:00Z"),
             right(game_id="401909319", settled_at="2026-11-26T06:00:00Z"),
             right(game_id="401909320", issued_at="2026-11-25T17:00:50"),
             right(game_id="401909321", report={"forecast_time_utc": "2026-11-25T16:00:00Z"})],
        )
        self.assertEqual(result["by_model"][RIGHT], {"archived_n": 5, "eligible_settled_n": 1})
        self.assertEqual(result["excluded_from_shared_evidence"]["missing_cutoff"], 1)
        self.assertIsNone(result["same_cutoff_and_snapshot"]["metrics_by_model"][LEFT])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            audit([left(), left()], [right()])

    def test_benchmarks_exclude_post_cutoff_results_and_rescheduled_game_identity(self):
        date = datetime(2026, 11, 18, tzinfo=timezone.utc)
        history = [
            {"game_id": str(401909100 + i), "home": "PHI", "away": "MIA",
             "start_utc": (date + timedelta(days=i)).isoformat(),
             "collected_utc": (date + timedelta(days=i, hours=5)).isoformat(),
             "home_score": 120, "away_score": 111, "home_poss": 100, "away_poss": 100}
            for i in range(5)
        ]
        changed = [dict(history[-1], game_id="401909317", home_score=150),
                   dict(history[-1], game_id="401909222", away_score=150, collected_utc="2026-11-25T16:00:00Z")]
        clean = audit([left()], [right()], boxscores=history)["offline_benchmarks"]
        future = audit([left()], [right()], boxscores=history + changed)["offline_benchmarks"]
        self.assertEqual(clean, future)
        self.assertEqual(clean["n"], 1)
        self.assertEqual(clean["team_scoring_average"]["total_points_bias"], -12.0)
        self.assertEqual(clean["fixed_elo"]["winner_hit_pct"], 100.0)
        self.assertEqual(clean["models_on_benchmark_sample"][RIGHT]["n"], 1)
        missing = audit([left()], [right()], boxscores=history[:4])["offline_benchmarks"]
        self.assertEqual(missing["missing_benchmark_history_n"], 1)
        self.assertIsNone(missing["team_scoring_average"])


if __name__ == "__main__":
    unittest.main()
