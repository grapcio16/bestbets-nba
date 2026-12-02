"""Local SQLite coverage for prospective snapshots at several pregame cutoffs."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

import pandas as pd

from player_intelligence.lineup_scenarios import build_rotation_plan, compare_gtd
from player_intelligence.pregame_snapshot import build_snapshot
from player_intelligence.research_archive import ResearchArchive, lineup_forecast_envelope
from test_player_intelligence_lineup_scenarios import scenario_data
from test_player_intelligence_pregame_snapshot import NOW, TIP
from test_player_intelligence_research import forecast_pair


def planned_cases(*, cutoff=NOW, tip=TIP):
    evidence, logs = scenario_data()
    evidence["asof"] = cutoff
    evidence["fixture"]["start_utc"] = tip
    for report in evidence["reports"]:
        report["start_utc"] = tip
    snapshot = build_snapshot(**evidence)
    plan = compare_gtd(snapshot=snapshot, logs=logs, player_id="nba:101")
    return plan["scenarios"], snapshot, logs


def envelopes(plans, issued):
    return [lineup_forecast_envelope(plan, issued_at=issued) for plan in plans.values()]


class LineupArchiveTests(unittest.TestCase):
    def setUp(self):
        self.now = NOW + pd.Timedelta(minutes=1)
        self.archive = ResearchArchive(clock=lambda: self.now)
        self.addCleanup(self.archive.close)

    def test_multiple_cutoffs_and_scenarios_keep_legacy_archives(self):
        _, legacy, _ = forecast_pair()
        self.assertEqual(self.archive.append_batch(legacy), 4)
        self.assertEqual(self.archive.lineup_records(), [])
        self.assertIsNone(self.archive.db.execute(
            "SELECT name FROM sqlite_master WHERE name='player_lineup_forecast'").fetchone())
        cases, _, _ = planned_cases()
        self.assertEqual(self.archive.append_lineup_batch(envelopes(cases, self.now)), 2)
        self.assertEqual(self.archive.append_lineup_batch(envelopes(cases, self.now)), 0)
        cutoff = NOW + pd.Timedelta(hours=1)
        self.now = cutoff + pd.Timedelta(seconds=35)
        later, _, _ = planned_cases(cutoff=cutoff)
        self.assertEqual(self.archive.append_lineup_batch(envelopes(later, self.now)), 2)
        rows = self.archive.lineup_records()
        self.assertEqual(len(rows), 4)
        self.assertEqual({r["plan"]["asof"] for r in rows}, {NOW.isoformat(), cutoff.isoformat()})
        for current in (NOW, cutoff):
            paired = [r["plan"] for r in rows if r["plan"]["asof"] == current.isoformat()]
            self.assertEqual(len({p["evidence_sha256"] for p in paired}), 1)
            self.assertEqual(len({p["scenario_sha256"] for p in paired}), 2)
        self.assertCountEqual(self.archive.records(), legacy)

    def test_conflicting_evidence_at_same_cutoff_rolls_back_entire_batch(self):
        plans, snapshot, logs = planned_cases()
        original = lineup_forecast_envelope(plans["plays"], issued_at=self.now)
        self.assertEqual(self.archive.append_lineup_batch([original]), 1)
        revised = build_rotation_plan(snapshot=snapshot, logs=[dict(logs[0], PTS=32), *logs[1:]],
                                      assume_active_ids=["nba:101"])
        self.assertNotEqual(revised["evidence_sha256"], plans["plays"]["evidence_sha256"])
        with self.assertRaisesRegex(ValueError, "already archived with different evidence"):
            self.archive.append_lineup_batch(envelopes({"sits": plans["sits"], "revised": revised}, self.now))
        self.assertEqual(self.archive.lineup_records(), [original])

    def test_separate_tipoffs_for_rescheduled_games(self):
        original, _, _ = planned_cases()
        rescheduled, _, _ = planned_cases(tip=TIP + pd.Timedelta(hours=2))
        both = envelopes({"before": original["plays"], "after": rescheduled["plays"]}, self.now)
        self.assertEqual(self.archive.append_lineup_batch(both), 2)
        self.assertEqual({e["plan"]["game"]["game_id"] for e in both}, {original["plays"]["game"]["game_id"]})
        self.assertEqual(len({r["plan"]["game"]["start_utc"] for r in self.archive.lineup_records()}), 2)

    def test_no_replay_late_tampered_or_partial_records(self):
        plans, snapshot, logs = planned_cases()
        plan = plans["plays"]
        replay = lineup_forecast_envelope(plan, issued_at=self.now, mode="captured_replay")
        with self.assertRaisesRegex(ValueError, "only prospective"):
            self.archive.append_lineup_batch([replay])
        with self.assertRaisesRegex(ValueError, "outside pregame"):
            lineup_forecast_envelope(plan, issued_at=TIP - pd.Timedelta(minutes=15))
        with self.assertRaisesRegex(ValueError, "outside pregame"):
            lineup_forecast_envelope(plan, issued_at=NOW - pd.Timedelta(seconds=1))
        stale = lineup_forecast_envelope(plan, issued_at=NOW)
        self.now = NOW + pd.Timedelta(minutes=3)
        with self.assertRaisesRegex(ValueError, "backdated"):
            self.archive.append_lineup_batch([stale])
        record = lineup_forecast_envelope(plan, issued_at=self.now)
        changed = deepcopy(record)
        changed["plan"]["teams"]["BOS"]["active_players"][0]["minutes"] = 999
        self.assertNotEqual(changed, record)
        with self.assertRaisesRegex(ValueError, "record integrity"):
            self.archive.append_lineup_batch([changed])
        with self.assertRaisesRegex(ValueError, "projection integrity"):
            lineup_forecast_envelope(changed["plan"], issued_at=self.now)
        blocked = build_rotation_plan(snapshot=snapshot, logs=logs)
        with self.assertRaisesRegex(ValueError, "successful research"):
            lineup_forecast_envelope(blocked, issued_at=self.now)
        self.assertEqual(self.archive.lineup_records(), [])

    def test_deadline_rechecked_inside_transaction(self):
        plans, _, _ = planned_cases()
        now = TIP - pd.Timedelta(minutes=16)
        records = envelopes(plans, now)
        ticks = iter([now, now, TIP - pd.Timedelta(minutes=15)])
        archive = ResearchArchive(clock=lambda: next(ticks))
        self.addCleanup(archive.close)
        with self.assertRaisesRegex(ValueError, "deadline passed"):
            archive.append_lineup_batch(records)
        self.assertEqual(archive.lineup_records(), [])

        ticks = iter([now, now, now, TIP - pd.Timedelta(minutes=15)])
        archive = ResearchArchive(clock=lambda: next(ticks))
        self.addCleanup(archive.close)
        with self.assertRaisesRegex(ValueError, "deadline passed"):
            archive.append_lineup_batch(records)
        self.assertEqual(archive.lineup_records(), [])

    def test_guards_sqlite_update_delete_and_replace(self):
        plans, _, _ = planned_cases()
        records = envelopes(plans, self.now)
        self.archive.append_lineup_batch(records)
        for statement in ("UPDATE player_lineup_forecast SET payload='{}'", "DELETE FROM player_lineup_forecast",
                          "INSERT OR REPLACE INTO player_lineup_forecast SELECT * FROM player_lineup_forecast"):
            with self.subTest(statement=statement):
                with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable lineup forecast"):
                    self.archive.db.execute(statement)
                self.archive.db.rollback()
        self.assertCountEqual(self.archive.lineup_records(), records)

    def test_two_concurrent_identical_batches_append_once(self):
        plans, _, _ = planned_cases()
        records = envelopes(plans, self.now)
        with TemporaryDirectory() as temp:
            path = str(Path(temp) / "shadow.sqlite3")
            def append(_):
                archive = ResearchArchive(path, clock=lambda: self.now)
                try:
                    return archive.append_lineup_batch(records)
                finally:
                    archive.close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertCountEqual(list(pool.map(append, range(2))), [2, 0])
            archive = ResearchArchive(path)
            try:
                self.assertCountEqual(archive.lineup_records(), records)
            finally:
                archive.close()
