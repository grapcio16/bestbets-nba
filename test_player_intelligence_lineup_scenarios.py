"""Synthetic contract coverage for research lineup and minutes scenarios."""
import unittest

import pandas as pd

from player_intelligence.lineup_scenarios import EMPIRICAL_MODEL_ID, MODEL_ID, build_rotation_plan, compare_gtd
from player_intelligence.pregame_snapshot import build_snapshot
from player_intelligence.rotation import VERSION
from test_player_intelligence_pregame_snapshot import GID, NOW, TIP, fixture
from test_player_intelligence_research import observed_game


def scenario_data():
    source = fixture()
    report = source["reports"][0]
    source["reports"] = []
    roles = {100: "out", 101: "questionable", 207: "out"}
    logs = []
    for team, roster in source["rosters"].items():
        players = [{**player, "status": roles.get(player["nba_person_id"], "available")}
                   for player in roster["players"]]
        source["reports"].append(dict(report, team=team, players=players, evidence_ref=f"report-{team}"))
        for day in (1, 3, 6):
            start = NOW - pd.Timedelta(days=day)
            for i, player in enumerate(players):
                logs.append({"team": team, "player_id": f'nba:{player["nba_person_id"]}',
                             "game_id": f"nba:0022600{day:03d}", "start_utc": start,
                             "observed_at": start + pd.Timedelta(hours=4), "final_verified": True,
                             "regulation_only": True, "minutes": 36 - 2 * i,
                             "PTS": 20 - i, "REB": 5, "AST": 3, "FG3M": 2})
    return source, logs


def lineup(team, ids, *, kind="projected", published=NOW, captured=NOW):
    return {"team": team, "kind": kind, "verified": True, "game_id": GID,
            "home": "BOS", "away": "NYK", "start_utc": TIP,
            "published_at": published, "captured_at": captured, "evidence_ref": f"lineup-{team}-{kind}",
            "nba_person_ids": list(ids)}


class LineupScenarioTests(unittest.TestCase):
    def test_empirical_adapter_excludes_out_from_every_draw_and_hands_off_overtime(self):
        source, _ = scenario_data()
        logs = [row for j in range(1, 7)
                for row in observed_game(f"nba:0022600{j:03d}", NOW - pd.Timedelta(days=j), absent=j >= 4)]
        result = compare_gtd(snapshot=build_snapshot(**source), logs=logs, player_id="nba:101", n=100)
        self.assertEqual(result["status"], "shadow_conditional")
        for scenario, case in result["scenarios"].items():
            self.assertEqual(case["model_id"], EMPIRICAL_MODEL_ID)
            self.assertEqual(case["draws"], 100)
            for team, data in case["teams"].items():
                active = data["empirical"]["players"]
                ids = {p["player_id"] for p in active}
                self.assertNotIn("nba:100" if team == "BOS" else "nba:207", ids)
                self.assertEqual("nba:101" in ids, team == "BOS" and scenario == "plays")
                self.assertAlmostEqual(sum(p["minutes"]["mean"] for p in active), 240)
                self.assertAlmostEqual(sum(p["overtime_minutes_per_period"]["mean"] for p in active), 25)
                self.assertTrue(all(p["overtime_minutes_per_period"]["p90"] <= 5 for p in active))
        self.assertAlmostEqual(result["removed_regulation_minutes"], result["net_reallocated_regulation_minutes"])

    def test_empirical_request_without_complete_rotation_reports_missing_evidence(self):
        source, logs = scenario_data()
        result = build_rotation_plan(snapshot=build_snapshot(**source), logs=logs, assume_active_ids=["nba:101"], n=100)
        self.assertEqual(result["status"], "rotation_blocked")
        self.assertEqual(result["blockers"]["BOS"]["status"], "insufficient_complete_rotation_history")
        self.assertNotIn("teams", result)

    def test_same_evidence_gtd_two_balanced_rotations_and_shared_replacements(self):
        source, logs = scenario_data()
        snapshot = build_snapshot(**source)
        evidence = [lineup("BOS", range(101, 106)), lineup("NYK", range(200, 205), kind="confirmed")]
        result = compare_gtd(snapshot=snapshot, logs=iter(logs), lineups=iter(evidence), player_id="nba:101")
        self.assertEqual(result["status"], "shadow_conditional")
        self.assertNotIn("probability", result)
        plays, sits = (result["scenarios"][branch] for branch in ("plays", "sits"))
        self.assertEqual(plays["model_id"], MODEL_ID)
        self.assertNotEqual(plays["model_id"], VERSION)
        self.assertEqual(plays["evidence_sha256"], sits["evidence_sha256"])
        self.assertNotEqual(plays["scenario_sha256"], sits["scenario_sha256"])
        self.assertEqual(plays["teams"]["BOS"]["lineup"]["status"], "projected")
        self.assertEqual(sits["teams"]["BOS"]["lineup"]["status"], "projected_incomplete")
        self.assertEqual(sits["teams"]["BOS"]["lineup"]["vacated_starter_ids"], ["nba:101"])
        self.assertEqual(sits["teams"]["NYK"]["lineup"]["status"], "confirmed")
        self.assertEqual(plays["teams"]["NYK"], sits["teams"]["NYK"])
        for case in (plays, sits):
            for team, team_plan in case["teams"].items():
                players = team_plan["active_players"]
                excluded = {p["player_id"] for p in team_plan["excluded_players"]}
                self.assertEqual(excluded & {p["player_id"] for p in players}, set())
                self.assertIn("nba:100" if team == "BOS" else "nba:207", excluded)
                self.assertAlmostEqual(sum(p["minutes"] for p in players), 240)
                self.assertAlmostEqual(sum(p["overtime_minutes_per_period"] for p in players), 25)
                self.assertTrue(all(0 < p["minutes"] <= 48 and 0 < p["overtime_minutes_per_period"] <= 5
                                    for p in players))
                self.assertTrue(all(p["PRA"] == p["PTS"] + p["REB"] + p["AST"] for p in players))
        self.assertGreater(len(result["replacement_minutes"]), 1)
        self.assertAlmostEqual(sum(p["minutes_delta"] for p in result["replacement_minutes"]),
                               result["removed_regulation_minutes"])

    def test_missing_stale_and_not_submitted_reports_block_even_explicit_assumptions(self):
        for state in ("missing_report", "stale_report", "not_submitted"):
            with self.subTest(state=state):
                source, logs = scenario_data()
                if state == "missing_report":
                    source["reports"].pop()
                elif state == "stale_report":
                    source["reports"][-1]["published_at"] = NOW - pd.Timedelta(hours=7)
                else:
                    source["reports"][-1].update(submission="not_submitted", players=[])
                result = build_rotation_plan(snapshot=build_snapshot(**source), logs=logs,
                                             assume_active_ids=["nba:101"])
                self.assertEqual(result["status"], "unverified_injury_report")
                self.assertEqual(result["report_states"]["NYK"], state)
                self.assertNotIn("teams", result)

    def test_missing_availability_or_evidence_does_not_emit_partial_forecast(self):
        source, logs = scenario_data()
        result = build_rotation_plan(snapshot=build_snapshot(**source), logs=logs)
        self.assertEqual(result["blockers"]["BOS"]["unresolved_player_ids"], ["nba:101"])
        self.assertNotIn("teams", result)
        source["reports"][0]["players"] = source["reports"][0]["players"][:-1]
        result = build_rotation_plan(snapshot=build_snapshot(**source), logs=logs, assume_active_ids=["nba:101"])
        self.assertEqual(result["blockers"]["BOS"]["unresolved_player_ids"], ["nba:109"])
        result = build_rotation_plan(snapshot=build_snapshot(**source), logs=[], assume_active_ids=["nba:101", "nba:109"])
        self.assertEqual(result["blockers"]["BOS"]["status"], "insufficient_player_evidence")
        self.assertNotIn("teams", result)

    def test_out_blocks_override_and_conflicting_confirmation(self):
        source, logs = scenario_data()
        snapshot = build_snapshot(**source)
        with self.assertRaisesRegex(ValueError, "verified OUT"):
            build_rotation_plan(snapshot=snapshot, logs=logs, assume_active_ids=["nba:100", "nba:101"])
        with self.assertRaisesRegex(ValueError, "GTD status"):
            compare_gtd(snapshot=snapshot, logs=logs, player_id="nba:100")
        result = build_rotation_plan(snapshot=snapshot, logs=logs, assume_active_ids=["nba:101"],
                                     lineups=[lineup("BOS", range(100, 105), kind="confirmed")])
        self.assertEqual(result["blockers"]["BOS"], {"status": "confirmed_lineup_conflict", "player_ids": ["nba:100"]})
        self.assertNotIn("teams", result)

    def test_fingerprint_and_history_cutoff_invariants(self):
        source, logs = scenario_data()
        snapshot = build_snapshot(**source)
        kwargs = dict(snapshot=snapshot, assume_active_ids=["nba:101"])
        clean = build_rotation_plan(logs=logs, **kwargs)
        extra = [dict(logs[0], game_id="future", observed_at=NOW + pd.Timedelta(seconds=1)),
                 dict(logs[0], game_id=GID), dict(logs[1], team="NYK", game_id="before-transfer")]
        future_lineup = lineup("BOS", range(101, 106), captured=NOW + pd.Timedelta(seconds=1))
        replay = build_rotation_plan(logs=[*reversed(logs), *extra], lineups=[future_lineup], **kwargs)
        self.assertEqual(replay, clean)
        self.assertEqual(replay["teams"]["BOS"]["lineup"]["status"], "unknown")
        updated = build_rotation_plan(logs=[dict(logs[0], PTS=25), *logs[1:]], **kwargs)
        self.assertNotEqual(updated["evidence_sha256"], clean["evidence_sha256"])
        snapshot["availability"][0]["status"] = "available"
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            build_rotation_plan(logs=logs, **kwargs)

    def test_new_injury_report_and_eligible_projection_change_for_gtd_to_out(self):
        source, logs = scenario_data()
        capture = build_snapshot(**source)
        old = compare_gtd(snapshot=capture, logs=logs, player_id="nba:101")
        updated = source["reports"][0]
        rows = [dict(row, status="out") if row["nba_person_id"] == 101 else row for row in updated["players"]]
        source["reports"].append(dict(updated, players=rows, published_at=NOW, evidence_ref="updated-bos"))
        new = build_snapshot(**source)
        result = build_rotation_plan(snapshot=new, logs=logs)
        self.assertNotEqual(new["snapshot_sha256"], capture["snapshot_sha256"])
        self.assertNotEqual(old["evidence_sha256"], result["evidence_sha256"])
        self.assertEqual({p["player_id"] for p in result["teams"]["BOS"]["excluded_players"]}, {"nba:100", "nba:101"})

    def test_lineup_conflicts_transfer_and_confirmation(self):
        source, logs = scenario_data()
        kwargs = dict(snapshot=build_snapshot(**source), logs=logs, assume_active_ids=["nba:101"])
        prior = lineup("BOS", range(101, 106), kind="confirmed", published=NOW - pd.Timedelta(minutes=20))
        projected = lineup("BOS", range(102, 107))
        result = build_rotation_plan(lineups=[projected, prior], **kwargs)
        self.assertEqual(result["teams"]["BOS"]["lineup"]["starter_ids"], [f"nba:{i}" for i in range(101, 106)])
        with self.assertRaisesRegex(ValueError, "same-publication"):
            build_rotation_plan(lineups=[projected, lineup("BOS", range(103, 108))], **kwargs)
        with self.assertRaisesRegex(ValueError, "verified roster"):
            build_rotation_plan(lineups=[lineup("BOS", [101, 102, 103, 104, 200])], **kwargs)
        with self.assertRaisesRegex(ValueError, "fixture identity"):
            build_rotation_plan(lineups=[dict(projected, start_utc=TIP + pd.Timedelta(hours=1))], **kwargs)

    def test_too_few_active_players_blocks_a_forced_48_minute_rotation(self):
        source, logs = scenario_data()
        for row in source["reports"][0]["players"]:
            if row["nba_person_id"] >= 106:
                row["status"] = "out"
        result = build_rotation_plan(snapshot=build_snapshot(**source), logs=logs, assume_active_ids=["nba:101"])
        self.assertEqual(result["blockers"]["BOS"], {"status": "insufficient_rotation_depth", "eligible_players": 5})
