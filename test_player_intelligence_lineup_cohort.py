"""Synthetic checks for a prospective panel with explicit missing-case counts."""
from copy import deepcopy
import unittest

import pandas as pd

from player_intelligence.lineup_cohort import declare_lineup_case, evaluate_lineup_cohort
from player_intelligence.lineup_scenarios import EMPIRICAL_MODEL_ID, MODEL_ID, build_rotation_plan
from player_intelligence.pregame_snapshot import build_snapshot, snapshot_digest
from player_intelligence.research_archive import ResearchArchive, lineup_forecast_envelope
from test_player_intelligence_lineup_scenarios import scenario_data
from test_player_intelligence_pregame_snapshot import GID, NOW, TIP
from test_player_intelligence_research import observed_game


def inputs(cutoff=NOW):
    source, _ = scenario_data()
    snapshot = build_snapshot(**dict(source, asof=cutoff))
    logs = [row for j in range(1, 7)
            for row in observed_game(f"nba:0022600{j:03d}", NOW - pd.Timedelta(days=j), absent=j >= 4)]
    actuals = observed_game(GID, TIP, absent=True)
    return snapshot, logs, actuals


def declaration(snapshot, *, active=True, cutoff=None, tip=None):
    game = snapshot["game"] if tip is None else dict(snapshot["game"], start_utc=tip)
    assumptions = {"active_ids" if active else "out_ids": ["nba:101"]}
    return declare_lineup_case(game=game, cutoff_utc=cutoff or snapshot["asof"], assumptions=assumptions,
                               schedule_evidence_ref="synthetic-schedule", clock=lambda: NOW - pd.Timedelta(minutes=10))


def records(snapshot, logs, *, active=True):
    args = {"assume_active_ids" if active else "assume_out_ids": ["nba:101"]}
    return [lineup_forecast_envelope(build_rotation_plan(snapshot=snapshot, logs=logs, n=n, **args),
                                    issued_at=snapshot["asof"]) for n in (None, 100)]


class LineupCohortTests(unittest.TestCase):
    def test_two_versions_pair_from_archived_records_on_identical_source_data(self):
        snapshot, logs, actuals = inputs()
        rows = records(snapshot, logs)
        point, empirical = (row["plan"] for row in rows)
        self.assertNotEqual(point["evidence_sha256"], empirical["evidence_sha256"])
        self.assertEqual(point["comparison_sha256"], empirical["comparison_sha256"])
        archive = ResearchArchive(clock=lambda: NOW)
        self.addCleanup(archive.close)
        self.assertEqual(archive.append_lineup_batch(rows), 2)
        report = evaluate_lineup_cohort(declarations=[declaration(snapshot)], forecasts=archive.lineup_records(),
                                        actuals=actuals, asof=TIP + pd.Timedelta(hours=6))
        self.assertEqual(report["distinct_fully_paired_games"], 1)
        self.assertTrue(report["cases"][0]["fully_paired"])
        metrics = report["cases"][0]["metrics"]
        self.assertEqual((metrics["paired_players"], metrics["played"], metrics["dnp"]), (20, 19, 1))
        self.assertEqual(metrics["models"][MODEL_ID]["interval_80_n"]["PTS"], 0)
        self.assertEqual(metrics["models"][EMPIRICAL_MODEL_ID]["interval_80_n"]["PTS"], 18)
        self.assertEqual(metrics["paired_interval_80_n"]["PTS"], 0)

    def test_multiple_cutoffs_and_gtd_variants_never_inflate_game_count(self):
        declarations, forecasts = [], []
        for cutoff in (NOW, NOW + pd.Timedelta(hours=1)):
            snapshot, logs, actuals = inputs(cutoff)
            for active in (True, False):
                declarations.append(declaration(snapshot, active=active))
                forecasts.extend(records(snapshot, logs, active=active))
        report = evaluate_lineup_cohort(declarations=declarations, forecasts=forecasts, actuals=actuals,
                                        asof=TIP + pd.Timedelta(hours=6))
        self.assertEqual(report["coverage"], {"paired_descriptive": 4})
        self.assertEqual(report["distinct_scored_games"], report["distinct_fully_paired_games"])
        self.assertEqual(report["distinct_scored_games"], 1)
        self.assertEqual({row["metrics"]["played"] for row in report["cases"]}, {19})

    def test_missing_declared_games_and_unlisted_favorable_variants_remain_visible(self):
        snapshot, logs, actuals = inputs()
        early = declaration(snapshot)
        late = declaration(snapshot, cutoff=NOW + pd.Timedelta(hours=1))
        other = dict(late["game"], game_id="nba:0022600999")
        pending = declare_lineup_case(game=other, cutoff_utc=NOW + pd.Timedelta(hours=2), assumptions={},
                                      schedule_evidence_ref="other-synthetic-schedule", clock=lambda: NOW)
        report = evaluate_lineup_cohort(declarations=[early, late, pending],
                                        forecasts=records(snapshot, logs, active=False), actuals=actuals,
                                        asof=NOW + pd.Timedelta(hours=1, minutes=15))
        self.assertEqual(report["declared_cases"], 3)
        self.assertEqual(report["coverage"], {"missing_forecast": 2, "pending_cutoff": 1})
        self.assertEqual(report["unlisted_forecasts"], 2)
        self.assertEqual(report["distinct_scored_games"], 0)

    def test_changed_history_or_old_unbound_plan_cannot_be_paired(self):
        snapshot, logs, actuals = inputs()
        point, empirical = records(snapshot, logs)
        changed = records(snapshot, [dict(logs[0], PTS=28), *logs[1:]])[1]
        old = {key: value for key, value in empirical["plan"].items() if key not in {"comparison_sha256", "plan_sha256"}}
        old = lineup_forecast_envelope({**old, "plan_sha256": snapshot_digest(old)}, issued_at=NOW)
        for incompatible in (changed, old):
            with self.subTest(incompatible=incompatible["record_sha256"]):
                report = evaluate_lineup_cohort(declarations=[declaration(snapshot)], forecasts=[point, incompatible],
                                                actuals=actuals, asof=TIP + pd.Timedelta(hours=6))
                self.assertEqual(report["coverage"], {"evidence_mismatch": 1})
                self.assertIsNone(report["cases"][0]["metrics"])

    def test_future_boxscore_and_reschedule_do_not_settle_old_fixture(self):
        snapshot, logs, actuals = inputs()
        future = evaluate_lineup_cohort(declarations=[declaration(snapshot)], forecasts=records(snapshot, logs),
                                        actuals=actuals, asof=TIP + pd.Timedelta(hours=4))
        self.assertEqual(future["coverage"], {"no_paired_evidence": 1})
        delayed = observed_game(GID, TIP + pd.Timedelta(hours=1), absent=False)
        after = evaluate_lineup_cohort(declarations=[declaration(snapshot)], forecasts=records(snapshot, logs),
                                       actuals=delayed, asof=TIP + pd.Timedelta(hours=7))
        self.assertEqual(after["cases"][0]["metrics"]["paired_players"], 0)
        with self.assertRaisesRegex(ValueError, "conflicting verified final tipoffs"):
            evaluate_lineup_cohort(declarations=[declaration(snapshot)], forecasts=[],
                                   actuals=[*actuals, *delayed], asof=TIP + pd.Timedelta(hours=7))

    def test_missing_or_unforecast_actual_player_keeps_game_partial(self):
        snapshot, logs, actuals = inputs()
        partial = [row for row in actuals if row["player_id"] != "nba:100"]
        partial.append(dict(partial[0], player_id="nba:990"))
        report = evaluate_lineup_cohort(declarations=[declaration(snapshot)], forecasts=records(snapshot, logs),
                                        actuals=partial, asof=TIP + pd.Timedelta(hours=6))
        self.assertEqual(report["distinct_scored_games"], 1)
        self.assertEqual(report["distinct_fully_paired_games"], 0)
        self.assertEqual(report["cases"][0]["unforecast_actual_players"], 1)
        self.assertEqual(report["cases"][0]["metrics"]["missing_actual_players"], 1)
        self.assertEqual(report["cases"][0]["metrics"]["dnp"], 0)

    def test_late_or_tampered_cases_and_replay_are_rejected(self):
        snapshot, logs, actuals = inputs()
        with self.assertRaisesRegex(ValueError, "declared before"):
            declare_lineup_case(game=snapshot["game"], cutoff_utc=NOW, assumptions={},
                                schedule_evidence_ref="present", clock=lambda: NOW + pd.Timedelta(seconds=1))
        case = declaration(snapshot)
        modified = deepcopy(case)
        modified["assumptions"]["active_ids"] = []
        args = {"actuals": actuals, "asof": TIP + pd.Timedelta(hours=6)}
        with self.assertRaisesRegex(ValueError, "declaration integrity"):
            evaluate_lineup_cohort(declarations=[modified], forecasts=[], **args)
        with self.assertRaisesRegex(ValueError, "duplicate lineup case"):
            evaluate_lineup_cohort(declarations=[case, case], forecasts=[], **args)
        point = records(snapshot, logs)[0]["plan"]
        replay = lineup_forecast_envelope(point, issued_at=NOW, mode="captured_replay")
        with self.assertRaisesRegex(ValueError, "only prospective"):
            evaluate_lineup_cohort(declarations=[case], forecasts=[replay], **args)
