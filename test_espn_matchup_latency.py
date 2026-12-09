"""Network-free regression checks for on-demand ESPN matchup history loading."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from types import ModuleType
from unittest.mock import Mock, patch
import sys

import pandas as pd

from espn_player_data import (matchup_espn_logs, prefetch_matchup_boxscores,
                              _BOX_PREFETCH_LOCK, _BOX_PREFETCH_PENDING)


class MatchupHistoryLatencyTests(unittest.TestCase):
    @staticmethod
    def cached_sources():
        """Stub disk-cache reads without importing network-facing dependencies."""
        module = ModuleType("sources")
        module.read_cache = Mock(return_value=(None, None))
        module.store_cache = Mock()
        return module

    @staticmethod
    def history(per_team):
        rows = []
        for team in ("IND", "PHI"):
            for index in range(per_team):
                rows.append({
                    "game_id": str(401000000 + index + (100 if team == "IND" else 200)),
                    "start_utc": pd.Timestamp("2026-11-01T00:00:00Z") + pd.Timedelta(days=index),
                    "status_code": 3,
                    "home": team,
                    "away": "BOS" if team == "IND" else "NYK",
                })
        return pd.DataFrame(rows)

    @staticmethod
    def selected_game():
        return {"game_id": "401999999", "start_utc": "2026-11-15T00:00:00Z",
                "home": "PHI", "away": "IND"}

    def test_utah_boxscore_aliases_keep_players_for_both_sides(self):
        from espn_player_data import parse_summary

        for side in ("home", "away"):
            for alias in ("UTAH", "UT", "UTA"):
                with self.subTest(side=side, alias=alias):
                    other = "away" if side == "home" else "home"
                    game = {side: "UTA", other: "PHX", "game_id": "401999999",
                            "start_utc": "2026-11-28T00:00:00Z"}
                    group = {"labels": ["MIN", "PTS", "REB", "AST", "3PT"],
                             "athletes": [{"athlete": {"id": "123", "displayName": "Test Guard"},
                                           "stats": ["31:30", "20", "5", "4", "2-6"]}]}
                    payload = {"boxscore": {"players": [
                        {"team": {"abbreviation": alias}, "statistics": [group]},
                        {"team": {"abbreviation": "BOS"}, "statistics": [group]},
                    ]}}
                    rows = parse_summary(payload, game)
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0]["TEAM_ABBREVIATION"], "UTA")
                    self.assertEqual(rows[0]["OPPONENT"], "PHX")
                    self.assertEqual(rows[0]["PTS"], 20.0)
                    self.assertEqual(rows[0]["MIN"], 31.5)
                    self.assertEqual(rows[0]["MATCHUP"], "UTA vs. PHX" if side == "home" else "UTA @ PHX")

    def test_expired_failure_cache_does_not_permanently_block_boxscore(self):
        from espn_player_data import _obtain_final_boxscore

        game = {"game_id": "401999999", "home": "UTA", "away": "PHX"}
        rows = [{"TEAM_ABBREVIATION": "UTA", "PLAYER_NAME": "Test Guard"}]
        for stale in (True, False):
            with self.subTest(stale=stale):
                fake = self.cached_sources()
                fake.read_cache.return_value = ({"empty": True}, {"stale": stale})
                with (patch.dict(sys.modules, {"sources": fake}),
                      patch("espn_player_data.fetch_boxscore", return_value=rows) as fetch):
                    _, actual, ok = _obtain_final_boxscore(game)
                fake.read_cache.assert_called_once_with("espn-summary-failed-v2-401999999", 15*60)
                self.assertEqual(ok, stale)
                self.assertEqual(actual, rows if stale else [])
                self.assertEqual(fetch.call_count, int(stale))

    def test_prefetch_retries_expired_failure_cache(self):
        fake = self.cached_sources()
        fake.read_cache = Mock(side_effect=lambda key, ttl:
            ({"empty": True}, {"stale": True}) if key.startswith("espn-summary-failed-v2-")
            else (None, None))
        with _BOX_PREFETCH_LOCK:
            _BOX_PREFETCH_PENDING.clear()
        try:
            with (patch.dict(sys.modules, {"sources": fake}),
                  patch("espn_player_data.fetch_boxscore", return_value=[]) as fetch):
                self.assertEqual(prefetch_matchup_boxscores(self.history(1), self.selected_game()), 2)
                with _BOX_PREFETCH_LOCK:
                    pending = list(_BOX_PREFETCH_PENDING.values())
                for f in pending:
                    f.result(timeout=5)
                self.assertEqual(fetch.call_count, 2)
        finally:
            with _BOX_PREFETCH_LOCK:
                _BOX_PREFETCH_PENDING.clear()

    def test_all_fourteen_boxscores_share_one_bounded_request_wave(self):
        received = []

        def fake_fetch(game):
            received.append(game["game_id"])
            return [{"GAME_ID": game["game_id"], "TEAM_ABBREVIATION": game["home"],
                     "PLAYER_NAME": "Test " + game["home"], "PTS": 12}]

        with (patch.dict(sys.modules, {"sources": self.cached_sources()}),
              patch("espn_player_data.fetch_boxscore", side_effect=fake_fetch),
              patch("espn_player_data.ThreadPoolExecutor", wraps=ThreadPoolExecutor) as pool):
            data, meta = matchup_espn_logs(self.history(7), self.selected_game())

        pool.assert_called_once_with(max_workers=14)
        self.assertEqual(len(received), 14)
        self.assertEqual(data["GAME_ID"].nunique(), 14)
        self.assertEqual(set(data["TEAM_ABBREVIATION"]), {"IND", "PHI"})
        self.assertIn("IND: 7/7", meta["coverage"])
        self.assertIn("PHI: 7/7", meta["coverage"])
        self.assertFalse(meta["stale"])

    def test_duplicate_events_do_not_reduce_distinct_matchup_sample(self):
        from espn_player_data import _recent_matchup_events

        history = self.history(3)
        duplicate = history.iloc[[2, 5]]
        history = pd.concat([history, duplicate, duplicate], ignore_index=True)
        chosen = _recent_matchup_events(history, self.selected_game(), 3)
        self.assertEqual(len(chosen), 6)
        for team in ("IND", "PHI"):
            self.assertEqual(sum(team in (g["home"], g["away"])
                                 for g in chosen.values()), 3)
        self.assertEqual(_recent_matchup_events(history, self.selected_game(), 0), {})

    def test_shared_head_to_head_counts_for_both_teams_without_duplicate_fetch(self):
        from espn_player_data import _recent_matchup_events

        history = pd.concat([self.history(2), pd.DataFrame([{
            "game_id": "401777777", "start_utc": pd.Timestamp("2026-11-10T00:00:00Z"),
            "status_code": 3, "home": "PHI", "away": "IND",
        }])], ignore_index=True)
        chosen = _recent_matchup_events(history, self.selected_game(), 2)
        self.assertEqual(len(chosen), 3)
        self.assertIn("401777777", chosen)
        for team in ("IND", "PHI"):
            self.assertEqual(sum(team in (g["home"], g["away"])
                                 for g in chosen.values()), 2)

    def test_small_history_does_not_spawn_unused_workers(self):
        with (patch.dict(sys.modules, {"sources": self.cached_sources()}),
              patch("espn_player_data.fetch_boxscore", return_value=[]),
              patch("espn_player_data.ThreadPoolExecutor", wraps=ThreadPoolExecutor) as pool):
            data, meta = matchup_espn_logs(self.history(1), self.selected_game())

        pool.assert_called_once_with(max_workers=2)
        self.assertTrue(data.empty)
        self.assertIn("0/2 boxscore", meta["coverage"])

    def test_background_warmup_and_foreground_share_actual_boxscores(self):
        release = Event()
        mutex = Lock()
        requested = []

        def slow_boxscore(game):
            with mutex:
                requested.append(game["game_id"])
            if not release.wait(timeout=4):
                raise TimeoutError("Test warm-up did not release pending requests")
            return [{"GAME_ID": game["game_id"], "TEAM_ABBREVIATION": game["home"],
                     "PLAYER_NAME": "Test " + game["home"], "PTS": 12}]

        with _BOX_PREFETCH_LOCK:
            _BOX_PREFETCH_PENDING.clear()
        try:
            with (patch.dict(sys.modules, {"sources": self.cached_sources()}),
                  patch("espn_player_data.fetch_boxscore", side_effect=slow_boxscore)):
                launched = prefetch_matchup_boxscores(self.history(7), self.selected_game())
                self.assertEqual(launched, 14)
                with ThreadPoolExecutor(max_workers=1) as pool:
                    foreground = pool.submit(matchup_espn_logs,
                                             self.history(7), self.selected_game())
                    release.set()
                    data, meta = foreground.result(timeout=5)
            self.assertEqual(len(requested), 14, "Do not fetch twice during prefetch")
            self.assertEqual(data["GAME_ID"].nunique(), 14)
            self.assertFalse(meta["stale"])
        finally:
            release.set()
            with _BOX_PREFETCH_LOCK:
                _BOX_PREFETCH_PENDING.clear()

    def test_background_warmup_skips_already_cached_final_boxscores(self):
        fake = self.cached_sources()
        fake.read_cache = Mock(side_effect=lambda key, ttl:
            ({"boxscore": {}}, {"stale": False}) if key.startswith("espn-final-summary-")
            else (None, None))
        with (patch.dict(sys.modules, {"sources": fake}),
              patch("espn_player_data.fetch_boxscore") as fetch):
            submitted = prefetch_matchup_boxscores(self.history(7), self.selected_game())
        self.assertEqual(submitted, 0)
        fetch.assert_not_called()


class TeamFallbackCoverageTests(unittest.TestCase):
    def test_duplicates_and_other_team_rows_do_not_inflate_coverage(self):
        from roster_data import team_recent_logs

        history = pd.DataFrame([
            {"game_id": "401000003", "start_utc": "2020-01-03T00:00:00Z",
             "status_code": 3, "home": "IND", "away": "BOS"},
            {"game_id": "401000003", "start_utc": "2020-01-03T00:00:00Z",
             "status_code": 3, "home": "IND", "away": "BOS"},
            {"game_id": "401000002", "start_utc": "2020-01-02T00:00:00Z",
             "status_code": 3, "home": "IND", "away": "NYK"},
            {"game_id": "401000001", "start_utc": "2020-01-01T00:00:00Z",
             "status_code": 3, "home": "IND", "away": "PHI"},
        ])
        def boxscore(game):
            eid = game["game_id"]
            if eid == "401000003":
                return [{"GAME_ID": eid, "TEAM_ABBREVIATION": "BOS", "PLAYER_ID": "1"}]
            if eid == "401000002":
                return [{"GAME_ID": "401999999", "TEAM_ABBREVIATION": "IND", "PLAYER_ID": "2"}]
            return [{"GAME_ID": eid, "TEAM_ABBREVIATION": "IND", "PLAYER_ID": "3"}]

        with (patch("simulation_sources.historical_espn_results", return_value=(history, "")),
              patch("roster_data.failure_backoff_active", return_value=False),
              patch("espn_player_data.fetch_boxscore", side_effect=boxscore) as fetch):
            data, meta = team_recent_logs("IND", "2019-20", games_per_team=3)
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual({call.args[0]["game_id"] for call in fetch.call_args_list},
                         {"401000001", "401000002", "401000003"})
        self.assertEqual(data["GAME_ID"].tolist(), ["401000001"])
        self.assertEqual(meta["coverage"], "1/3 spotkań")
        self.assertTrue(meta["stale"])

    def test_zero_sample_never_fetches_boxscores(self):
        from roster_data import team_recent_logs

        history = pd.DataFrame([{
            "game_id": "401000001", "start_utc": "2020-01-01T00:00:00Z",
            "status_code": 3, "home": "IND", "away": "PHI",
        }])
        with (patch("simulation_sources.historical_espn_results", return_value=(history, "")),
              patch("espn_player_data.fetch_boxscore") as fetch):
            data, meta = team_recent_logs("IND", "2019-20", games_per_team=0)
        fetch.assert_not_called()
        self.assertTrue(data.empty)
        self.assertEqual(meta["coverage"], "0/0")


class GlobalCatalogEvidenceTests(unittest.TestCase):
    @staticmethod
    def roster(ids):
        return pd.DataFrame([{"PLAYER_ID": str(i), "PLAYER_NAME": f"Test Athlete {i}",
                              "TEAM_ABBREVIATION": "IND"} for i in ids])

    def build(self, first, retry):
        from global_player_catalog import build_global_catalog
        fetch = Mock(side_effect=[first, retry])
        with patch("global_player_catalog.ESPN_TEAM_IDS", {"IND": 11}):
            catalog, meta = build_global_catalog(roster_fetch=fetch, max_workers=1)
        self.assertEqual(fetch.call_count, 2)
        return catalog, meta

    def test_equal_size_fresh_retry_replaces_stale_athlete_assignments(self):
        catalog, meta = self.build(
            (self.roster(range(1, 8)), {"stale": True}),
            (self.roster(range(2, 9)), {"stale": False}),
        )
        self.assertEqual(set(catalog["PLAYER_ID"]), {str(i) for i in range(2, 9)})
        self.assertEqual(meta["stale_teams"], [])
        self.assertEqual(meta["sparse_teams"], ["IND"])

    def test_duplicate_roster_rows_do_not_hide_short_squad(self):
        catalog, meta = self.build(
            (self.roster([1, 1, 2, 3, 4, 5, 6, 7]), {"stale": False}),
            (self.roster(range(1, 9)), {"stale": False}),
        )
        self.assertEqual(len(catalog), 8)
        self.assertEqual(meta["team_counts"], {"IND": 8})
        self.assertEqual(meta["sparse_teams"], [])

    def test_missing_team_recovers_as_sparse_not_complete(self):
        catalog, meta = self.build(
            (pd.DataFrame(), {"stale": False}),
            (self.roster(range(1, 8)), {"stale": False}),
        )
        self.assertEqual(len(catalog), 7)
        self.assertEqual(meta["missing_teams"], [])
        self.assertEqual(meta["sparse_teams"], ["IND"])
        self.assertEqual(meta["teams_loaded"], 1)

    def test_larger_stale_retry_does_not_replace_fresh_roster(self):
        catalog, meta = self.build(
            (self.roster(range(1, 8)), {"stale": False}),
            (self.roster(range(2, 10)), {"stale": True}),
        )
        self.assertEqual(set(catalog["PLAYER_ID"]), {str(i) for i in range(1, 8)})
        self.assertEqual(meta["stale_teams"], [])
        self.assertEqual(meta["sparse_teams"], ["IND"])


class FinalSummaryCacheEvidenceTests(unittest.TestCase):
    GAME = {"game_id": "401999999", "away": "IND", "home": "PHI",
            "start_utc": "2026-11-15T00:00:00Z"}
    KEY = "espn-final-summary-401999999"

    @staticmethod
    def valid_payload():
        return {"header": {"id": "401999999", "competitions": [{
            "id": "401999999", "date": "2026-11-15T00:00:00Z",
            "status": {"type": {"completed": True, "state": "post"}},
            "competitors": [
                {"homeAway": "away", "team": {"abbreviation": "IND"}},
                {"homeAway": "home", "team": {"abbreviation": "PHI"}},
            ],
        }]}, "boxscore": {"players": [{
            "team": {"abbreviation": "IND"},
            "statistics": [{"labels": ["MIN", "PTS", "REB", "AST", "3PT"],
                            "athletes": [{"athlete": {"id": "123", "displayName": "Test Guard"},
                                          "stats": ["31:30", "20", "5", "4", "2-6"]}]}],
        }]}}

    def test_invalid_fresh_cache_is_replaced_and_valid_cache_reused(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import sources
        from espn_player_data import fetch_boxscore

        payload = self.valid_payload()
        with (TemporaryDirectory() as directory,
              patch.object(sources, "CACHE", Path(directory)),
              patch.object(sources, "http_json", return_value=payload) as http):
            sources.store_cache(self.KEY, {"boxscore": {}})
            rows = fetch_boxscore(self.GAME)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["PLAYER_ID"], "123")
            self.assertEqual(fetch_boxscore(self.GAME), rows)
            self.assertEqual(http.call_count, 1)
            cached, meta = sources.read_cache(self.KEY, 100*86400)
            self.assertEqual(cached, payload)
            self.assertFalse(meta["stale"])

    def test_wrong_game_date_side_or_nonfinal_summary_is_rejected(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import sources
        from espn_player_data import fetch_boxscore

        def wrong_header(p):
            p["header"]["id"] = "401111111"
        def wrong_competition(p):
            p["header"]["competitions"][0]["id"] = "401111111"
        def wrong_date(p):
            p["header"]["competitions"][0]["date"] = "2026-11-16T00:00:00Z"
        def wrong_side(p):
            p["header"]["competitions"][0]["competitors"][0]["team"]["abbreviation"] = "BOS"
        def live_game(p):
            p["header"]["competitions"][0]["status"]["type"] = {"completed": False, "state": "in"}

        for mutate in (wrong_header, wrong_competition, wrong_date, wrong_side, live_game):
            with (self.subTest(case=mutate.__name__), TemporaryDirectory() as directory,
                  patch.object(sources, "CACHE", Path(directory))):
                payload = self.valid_payload()
                mutate(payload)
                with patch.object(sources, "http_json", return_value=payload):
                    with self.assertRaises(RuntimeError):
                        fetch_boxscore(self.GAME)
                self.assertEqual(sources.read_cache(self.KEY, 100*86400), (None, None))

    def test_invalid_live_payload_does_not_poison_success_cache(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import sources
        from espn_player_data import fetch_boxscore

        for payload in (None, {}, {"boxscore": {"players": [None]}}):
            with (self.subTest(payload=payload), TemporaryDirectory() as directory,
                  patch.object(sources, "CACHE", Path(directory)),
                  patch.object(sources, "http_json", return_value=payload)):
                with self.assertRaises(RuntimeError):
                    fetch_boxscore(self.GAME)
                self.assertEqual(sources.read_cache(self.KEY, 100*86400), (None, None))


if __name__ == "__main__":
    unittest.main()
