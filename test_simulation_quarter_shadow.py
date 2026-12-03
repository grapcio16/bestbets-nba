"""HOOPZARO quarter shadow regression: no invented totals and no future games."""
import unittest
import numpy as np
import pandas as pd

from simulation_quarter_shadow import (
    MODEL_IDS, REGULATION_MODEL_IDS, build_quarter_forecasts, complete_quarter_history,
    forecast_game_quarters, generate_quarter_draws, quarter_performance_metrics,
    replay_regulation_quarters)
from simulation_engine import simulate_game
from tracker_automation import run_quarter_cycle


GAME = {
    "game_id": "402888888", "away": "DET", "home": "ATL",
    "start_utc": pd.Timestamp("2026-11-22T22:00:00Z")
}


def history():
    rows = []
    for idx in range(9):
        for team in ("ATL", "DET"):
            if team == "ATL":
                home, away = "ATL", "BKN"
                home_q, away_q = [36, 29, 24, 25], [24, 25, 26, 27]
            else:
                home, away = "ORL", "DET"
                home_q, away_q = [27, 26, 28, 28], [21, 29, 39, 22]
            row = {
                "game_id": str(402700000 + idx * 2 + (team == "DET")),
                "start_utc": pd.Timestamp("2026-11-01T00:00:00Z") + pd.Timedelta(days=idx),
                "home": home, "away": away, "home_score": sum(home_q),
                "away_score": sum(away_q), "status_code": 3,
            }
            row.update({f"home_q{q}": home_q[q-1] for q in range(1, 5)})
            row.update({f"away_q{q}": away_q[q-1] for q in range(1, 5)})
            rows.append(row)
    return pd.DataFrame(rows)


class QuarterShadowTest(unittest.TestCase):
    def setUp(self):
        self.past = history()
        rng = np.random.default_rng(44)
        self.home = rng.integers(100, 131, size=5000)
        self.away = rng.integers(97, 126, size=5000)

    def test_all_game_models_keep_every_draw_exact(self):
        for base, quarter_id in MODEL_IDS.items():
            with self.subTest(model=base):
                result = generate_quarter_draws(
                    self.past, GAME, self.home, self.away, base)
                self.assertIsNotNone(result)
                home_q, away_q, evidence = result
                np.testing.assert_array_equal(home_q.sum(axis=1), self.home)
                np.testing.assert_array_equal(away_q.sum(axis=1), self.away)
                self.assertGreaterEqual(evidence["home_sample"], 6)
                rows = forecast_game_quarters(
                    self.past, GAME, self.home, self.away, base)
                self.assertEqual(len(rows), 4)
                self.assertEqual({r["quarter"] for r in rows}, {1, 2, 3, 4})
                self.assertEqual({r["model_id"] for r in rows}, {quarter_id})
                self.assertAlmostEqual(
                    sum(r["home_points"] for r in rows), self.home.mean(), delta=.01)
                self.assertAlmostEqual(
                    sum(r["away_points"] for r in rows), self.away.mean(), delta=.01)
                for r in rows:
                    self.assertAlmostEqual(
                        r["home_win_pct"] + r["away_win_pct"] + r["tie_pct"], 100)

    def test_profile_and_draws_not_changed_by_future_results(self):
        base = "auto_context_full_v75"
        before = forecast_game_quarters(
            self.past, GAME, self.home, self.away, base)
        next_day = self.past.iloc[0].copy()
        next_day["game_id"] = "402999999"
        next_day["start_utc"] = GAME["start_utc"] + pd.Timedelta(hours=1)
        next_day["home_q1"] = 50
        next_day["home_q2"] = 18
        next_day["home_q3"] = 18
        next_day["home_q4"] = 24
        next_day["home_score"] = 110
        changed = pd.concat([self.past, pd.DataFrame([next_day])], ignore_index=True)
        after = forecast_game_quarters(
            changed, GAME, self.home, self.away, base)
        self.assertEqual(before, after)

    def test_regulation_and_overtime_partition_actual_parent_draws(self):
        past = self.past.assign(collected_utc=self.past["start_utc"] + pd.Timedelta(hours=4))
        for offset, parent in enumerate(MODEL_IDS):
            with self.subTest(parent=parent):
                mean = {"home": 111 + offset, "away": 109, "source": "fixture"}
                regulation = []
                summary, _, final_home, final_away = simulate_game(GAME, mean, regulation_sink=regulation)
                old_summary, _, old_home, old_away = simulate_game(GAME, mean)
                self.assertEqual(summary, old_summary)
                np.testing.assert_array_equal(final_home, old_home)
                np.testing.assert_array_equal(final_away, old_away)
                final = np.column_stack((final_home, final_away))
                result = replay_regulation_quarters(
                    past, GAME, cutoff_utc=GAME["start_utc"] - pd.Timedelta(hours=1),
                    base_model_id=parent, regulation_draws=regulation[0], final_draws=final)
                self.assertEqual(result["model_id"], REGULATION_MODEL_IDS[parent])
                self.assertNotEqual(result["model_id"], MODEL_IDS[parent])
                regulation_points = np.column_stack((result["home_quarters"].sum(axis=1),
                                                     result["away_quarters"].sum(axis=1)))
                np.testing.assert_array_equal(regulation_points, regulation[0])
                self.assertTrue((result["overtime_points"] > 0).any())
                np.testing.assert_array_equal(regulation_points + result["overtime_points"], final)

    def test_regulation_replay_limits_profiles_to_observed_fixture_evidence(self):
        cutoff = GAME["start_utc"] - pd.Timedelta(hours=6)
        draws = np.column_stack((np.full(5000, 110), np.full(5000, 101)))
        options = {"cutoff_utc": cutoff, "base_model_id": "auto_context_full_v75",
                   "regulation_draws": draws, "final_draws": draws}
        past = self.past.assign(collected_utc=cutoff)
        baseline = replay_regulation_quarters(past, GAME, **options)
        late = past.iloc[0].copy()
        late["home_q1"] += 6
        late["home_q2"] -= 6
        late["collected_utc"] = cutoff + pd.Timedelta(seconds=1)
        repeated_fixture = late.copy()
        repeated_fixture["game_id"] = GAME["game_id"]
        repeated_fixture["collected_utc"] = cutoff
        unverified = late.copy()
        unverified["game_id"] = "402912345"
        unverified["collected_utc"] = cutoff.tz_localize(None)
        changed = pd.concat([past, pd.DataFrame([late, repeated_fixture, unverified])], ignore_index=True)
        checked = replay_regulation_quarters(changed, GAME, **options)
        self.assertEqual(baseline["evidence"], checked["evidence"])
        np.testing.assert_array_equal(baseline["home_quarters"], checked["home_quarters"])
        self.assertIsNone(replay_regulation_quarters(self.past, GAME, **options))
        invalid_final = draws.copy()
        invalid_final[0, 1] += 1
        with self.assertRaisesRegex(ValueError, "overtime"):
            replay_regulation_quarters(past, GAME, **{**options, "final_draws": invalid_final})
        with self.assertRaisesRegex(ValueError, "pregame cutoff"):
            replay_regulation_quarters(past, GAME, **{**options, "cutoff_utc": GAME["start_utc"]})
        conflict = late.copy()
        conflict["collected_utc"] = cutoff
        with self.assertRaisesRegex(ValueError, "conflicting quarter evidence"):
            replay_regulation_quarters(pd.concat([past, pd.DataFrame([conflict])]), GAME, **options)

    def test_insufficient_history_does_not_invent_quarters(self):
        no_quarters = self.past.drop(columns=["home_q4"])
        self.assertEqual(forecast_game_quarters(
            no_quarters, GAME, self.home, self.away, "auto_legacy_v72"), [])
        self.assertEqual(forecast_game_quarters(
            self.past, GAME, self.home[:10], self.away, "auto_legacy_v72"), [])

    def test_tracker_reports_four_models_without_reforecasting_scores(self):
        scenarios = [{
            "game": GAME, "base_model_id": model,
            "home_draws": self.home, "away_draws": self.away
        } for model in MODEL_IDS]
        rows = build_quarter_forecasts(self.past, scenarios)
        self.assertEqual(len(rows), 16)
        saved_rows = []
        result = run_quarter_cycle(
            pd.DataFrame(), self.past, pd.Timestamp("2026-11-22T10:00:00Z"),
            save_quarter_forecasts=lambda data, season: (
                saved_rows.extend(data) or {"saved": len(data)}),
            settle_quarter_results=lambda completed: 0,
            parent_scenarios=scenarios,
        )
        self.assertEqual(result["new_quarter_rows"], 16)
        self.assertEqual(result["parent_models_with_quarter_forecasts"], 4)
        self.assertEqual(len(saved_rows), 16)

    def test_grouped_accuracy_excludes_unsettled(self):
        rows = forecast_game_quarters(
            self.past, GAME, self.home, self.away, "auto_legacy_v72")
        settled = []
        for row in rows:
            settled.append({
                **row, "home_actual": 28, "away_actual": 26,
            })
        settled.append({**rows[0], "home_actual": None, "away_actual": None})
        metrics = quarter_performance_metrics(pd.DataFrame(settled))
        self.assertEqual(len(metrics), 4)
        self.assertTrue((metrics["n"] == 1).all())
        self.assertTrue((metrics["team_mae"] >= 0).all())
        self.assertTrue((metrics["brier_3way"] >= 0).all())


    def test_settlement_never_grades_overtime_as_regulation_quarters(self):
        overtime = self.past.iloc[0].copy()
        overtime["game_id"] = "402912345"
        overtime["home_score"] = int(overtime["home_score"]) + 11
        rows = pd.concat([self.past, pd.DataFrame([overtime])], ignore_index=True)
        eligible = complete_quarter_history(rows, GAME["start_utc"])
        self.assertEqual(len(eligible), len(self.past))
        self.assertNotIn("402912345", set(eligible["game_id"].astype(str)))


    def test_admin_report_compares_identical_finished_games(self):
        from admin_model_performance import build_quarter_report
        records = []
        for model in MODEL_IDS:
            rows = forecast_game_quarters(
                self.past, GAME, self.home, self.away, model)
            records.extend({
                **row, "forecast_time_utc": pd.Timestamp("2026-11-22T10:00:00Z"),
                "home_actual": 30, "away_actual": 27,
            } for row in rows)
        report = build_quarter_report(pd.DataFrame(records))
        self.assertEqual(report["paired_games"], 1)
        self.assertEqual(len(report["models"]), 4)
        self.assertEqual(len(report["paired"]), 4)
        self.assertTrue(all(m["n_quarters"] == 4 for m in report["paired"]))


if __name__ == "__main__":
    unittest.main()
