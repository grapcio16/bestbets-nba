"""Offline performance regressions for the HOOPZARO public dashboard."""
import json
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Barrier, Lock
from unittest import mock

import pandas as pd

import sources
from bestbets_centre_data import build_centre_snapshot
from global_player_catalog import build_global_catalog
from roster_data import ESPN_TEAM_IDS


class DashboardPerformanceTest(unittest.TestCase):
    def test_simultaneous_nba_stats_requests_share_refresh_or_failure(self):
        previous = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)
        stats = pd.DataFrame([{"PTS": 22}])
        for unavailable in (False, True):
            with self.subTest(unavailable=unavailable), tempfile.TemporaryDirectory() as tmp, \
                 mock.patch.object(sources, "CACHE", Path(tmp)), \
                 mock.patch.object(sources, "now_utc", return_value=previous) as clock, \
                 mock.patch.object(sources, "import_module") as module:
                sources.store_cache("stats", [{"PTS": 18}])
                clock.return_value = previous + timedelta(hours=6)
                start = Barrier(8)

                def load_stats(**_kwargs):
                    time.sleep(0.04)
                    if unavailable:
                        raise TimeoutError("Test provider unavailable")
                    return mock.Mock(get_data_frames=mock.Mock(return_value=[stats]))

                def get(_):
                    start.wait(timeout=5)
                    return sources.nba_stats("stats", "Stats", {}, "stats")

                endpoint = module.return_value.Stats
                endpoint.side_effect = load_stats
                with ThreadPoolExecutor(max_workers=8) as pool:
                    results = list(pool.map(get, range(8)))

                endpoint.assert_called_once_with(timeout=7)
                expected_points = 18 if unavailable else 22
                self.assertTrue(all(frame.iloc[0]["PTS"] == expected_points for frame, _ in results))
                self.assertTrue(all(meta["stale"] is unavailable for _, meta in results))
                if unavailable:
                    self.assertTrue(all(meta["source"] == "stale cache" for _, meta in results))
                else:
                    self.assertCountEqual([meta["source"] for _, meta in results], ["NBA Stats"] + ["cache"] * 7)
                sources.nba_stats("stats", "Stats", {}, "stats", refresh=True)
                self.assertEqual(endpoint.call_count, 2)

    def test_cache_replacement_keeps_previous_entry_until_publish(self):
        replace = Path.replace
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(sources, "CACHE", Path(tmp)):
            sources.store_cache("stats", {"PTS": 18})

            def verify_staged(staged, target):
                self.assertEqual(sources.read_cache("stats")[0], {"PTS": 18})
                self.assertEqual(json.loads(staged.read_text())["payload"], {"PTS": 22})
                return replace(staged, target)

            with mock.patch.object(Path, "replace", autospec=True, side_effect=verify_staged) as publish:
                sources.store_cache("stats", {"PTS": 22})
                publish.assert_called_once()
            with mock.patch.object(Path, "replace", side_effect=OSError("Test write failure")):
                sources.store_cache("stats", {"PTS": 25})
            self.assertEqual(sources.read_cache("stats")[0], {"PTS": 22})
            self.assertEqual(list(Path(tmp).iterdir()), [sources.cache_file("stats")])

    def test_provider_retries_after_failure_backoff_expires(self):
        import espn_player_data

        observed = datetime(2026, 11, 29, 12, tzinfo=timezone.utc)
        game = {"game_id": "401000123"}
        scores = [{"PLAYER_ID": "17"}]
        stats = pd.DataFrame([{"PTS": 22}])
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(sources, "CACHE", Path(tmp)), \
             mock.patch.object(sources, "now_utc", return_value=observed) as clock, \
             mock.patch.object(espn_player_data, "fetch_boxscore", return_value=scores) as fetch, \
             mock.patch.object(sources, "import_module") as endpoint:
            endpoint.return_value.Stats.return_value.get_data_frames.return_value = [stats]
            sources.store_cache("nba-failure-stats", {"reason": "temporary"})
            sources.store_cache("espn-summary-failed-v2-401000123", {"empty": True})

            with self.assertRaises(RuntimeError):
                sources.nba_stats("stats", "Stats", {}, "stats")
            self.assertEqual(espn_player_data._obtain_final_boxscore(game), (game["game_id"], [], False))
            endpoint.assert_not_called()
            fetch.assert_not_called()

            clock.return_value = observed + timedelta(minutes=21)
            recovered, meta = sources.nba_stats("stats", "Stats", {}, "stats")
            pd.testing.assert_frame_equal(recovered, stats)
            self.assertEqual(meta["source"], "NBA Stats")
            self.assertEqual(espn_player_data._obtain_final_boxscore(game), (game["game_id"], scores, True))
            fetch.assert_called_once_with(game)

    def test_future_cache_entries_do_not_serve_data_or_suppress_recovery(self):
        now = datetime(2026, 12, 1, 0, 5, tzinfo=timezone.utc)
        future = now + timedelta(microseconds=1)
        scoreboard = {"events": [{"id": "current"}]}
        stats = pd.DataFrame([{"PTS": 22}])
        scoreboard_key = "espn-nba-scoreboard-month-202611"
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(sources, "CACHE", Path(tmp)), \
             mock.patch.object(sources, "now_utc", return_value=future) as clock, \
             mock.patch.object(sources, "http_json", return_value=scoreboard) as http, \
             mock.patch.object(sources, "import_module") as nba_module:
            nba_module.return_value.Stats.return_value.get_data_frames.return_value = [stats]
            sources.store_cache(scoreboard_key, {"events": [{"id": "future"}]})
            sources.store_cache("nba-failure-stats", {"reason": "temporary"})
            sources.store_cache("json-fetch-failure-" + scoreboard_key, {"failed": True})
            clock.return_value = now

            self.assertEqual(sources.read_cache(scoreboard_key), (None, None))
            self.assertFalse(sources.failure_backoff_active("json-fetch-failure-" + scoreboard_key, 120))
            actual, meta = sources.espn_month_scoreboard("202611")
            self.assertEqual(actual, scoreboard)
            self.assertEqual(meta["source"], "live")
            http.assert_called_once()
            self.assertEqual(sources.read_cache(scoreboard_key)[1]["timestamp"], now.isoformat())
            self.assertFalse(sources.read_cache(scoreboard_key)[1]["stale"])

            actual_stats, nba_meta = sources.nba_stats("stats", "Stats", {}, "stats")
            pd.testing.assert_frame_equal(actual_stats, stats)
            self.assertEqual(nba_meta["source"], "NBA Stats")
            nba_module.return_value.Stats.assert_called_once_with(timeout=7)

    def test_compact_hoopzaro_team_logos_preserves_content(self):
        """Repeated fixture logos should cross the iframe boundary just once."""
        logo = "data:image/png;base64," + "A" * 8000
        provider = lambda team: logo if team in ("BOS", "NYK") else ""
        games = pd.DataFrame([
            {
                "game_id": str(i + 1000),
                "start_utc": "2026-11-21T21:00:00Z",
                "away": "BOS", "home": "NYK",
                "away_score": None, "home_score": None,
                "status_code": 1, "status": "Scheduled",
            }
            for i in range(12)
        ])
        now = pd.Timestamp("2026-11-21T19:00:00Z")
        standard = build_centre_snapshot(games, now=now, logo_provider=provider)
        compact = build_centre_snapshot(
            games, now=now, logo_provider=provider, compact_logos=True
        )

        self.assertEqual(compact["team_logos"], {"BOS": logo, "NYK": logo})
        self.assertEqual(compact["games"][0]["away_logo"], "team-logo:BOS")
        self.assertEqual(compact["games"][0]["home_logo"], "team-logo:NYK")
        self.assertEqual(
            [x["id"] for x in standard["calendar_games"]],
            [x["id"] for x in compact["calendar_games"]],
        )
        self.assertEqual(
            [(g["away"], g["home"], g["state"]) for g in standard["games"]],
            [(g["away"], g["home"], g["state"]) for g in compact["games"]],
        )
        self.assertLess(
            len(json.dumps(compact)), len(json.dumps(standard)) * 0.4
        )

    def test_simultaneous_cached_espn_requests_fetch_once(self):
        """Independent sessions must not download the same expired key 8 times."""
        calls = []
        calls_lock = Lock()

        def fake_http(*_args, **_kwargs):
            with calls_lock:
                calls.append(1)
            time.sleep(0.04)
            return {"events": [{"id": "123"}]}

        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(sources, "CACHE", Path(tmp)), \
             mock.patch.object(sources, "http_json", side_effect=fake_http):
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(
                    lambda _: sources.memoized_json(
                        "one-expired-scoreboard", "https://example.invalid/",
                        ttl_seconds=120, request_timeout=2
                    ),
                    range(8),
                ))
        self.assertEqual(len(calls), 1)
        self.assertTrue(all(row[0]["events"][0]["id"] == "123" for row in results))
        self.assertFalse(any(meta.get("stale") for _, meta in results))

    def test_missing_nba_rosters_retry_in_bounded_parallel(self):
        """Two missing teams should retry simultaneously; verified IDs stay intact."""
        counts = {}
        counts_lock = Lock()
        parallel_retry = Barrier(2)

        def roster_fetch(team):
            with counts_lock:
                counts[team] = counts.get(team, 0) + 1
                attempt = counts[team]
            if team in ("DEN", "GSW"):
                if attempt == 1:
                    raise TimeoutError("Fake first-attempt failure")
                parallel_retry.wait(timeout=3)
            return pd.DataFrame([
                {"PLAYER_ID": str(100000 + 100 * ESPN_TEAM_IDS[team] + i),
                 "PLAYER_NAME": f"{team} athlete {i}",
                 "TEAM_ABBREVIATION": team,
                 "POSITION": "G", "ROSTER_STATUS": "Active"}
                for i in range(8)
            ]), {"stale": False}

        catalog, coverage = build_global_catalog(roster_fetch, max_workers=5)
        self.assertEqual(coverage["teams_loaded"], 30)
        self.assertEqual(counts["DEN"], 2)
        self.assertEqual(counts["GSW"], 2)
        self.assertEqual(coverage["retried_teams"], ["DEN", "GSW"])
        self.assertEqual(len(catalog), 240)


if __name__ == "__main__":
    unittest.main()
