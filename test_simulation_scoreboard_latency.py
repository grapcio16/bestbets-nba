"""Regression tests for concurrent, cached ESPN season scoreboard acquisition."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest.mock import Mock, patch
import sys
import unittest

import pandas as pd


class SeasonScoreboardLatencyTests(unittest.TestCase):
    @staticmethod
    def isolated_adapter(fetch):
        sources = ModuleType("sources")
        sources.espn_month_scoreboard = Mock(side_effect=fetch)
        sources.read_cache = Mock(return_value=(None, None))
        sources.parse_espn_schedule = lambda raw: pd.DataFrame([raw])
        path = Path(__file__).with_name("simulation_sources.py")
        spec = spec_from_file_location("test_isolated_simulation_sources", path)
        adapter = module_from_spec(spec)
        with patch.dict(sys.modules, {"sources": sources}):
            spec.loader.exec_module(adapter)
        return adapter, sources

    def test_independent_months_are_requested_in_one_concurrent_batch(self):
        def fetch(key, **kwargs):
            return {"key": key}, {"stale": False}

        adapter, sources = self.isolated_adapter(fetch)
        periods = [pd.Period("2026-10"), pd.Period("2026-11"),
                   pd.Period("2026-12")]
        with patch.object(adapter, "ThreadPoolExecutor", wraps=ThreadPoolExecutor) as pool:
            chunks, errors = adapter._season_scoreboard_months(periods)

        pool.assert_called_once_with(max_workers=3)
        self.assertEqual(errors, [])
        self.assertEqual([chunk.iloc[0]["key"] for chunk in chunks], [
            "202610", "202611", "202612",
        ])
        self.assertEqual(sources.espn_month_scoreboard.call_count, 3)
        for call in sources.espn_month_scoreboard.call_args_list:
            self.assertEqual(call.kwargs["ttl_seconds"], 45 * 60)

    def test_one_failed_month_does_not_hide_other_verified_months(self):
        def fetch(key, **kwargs):
            if key.endswith("202611"):
                raise RuntimeError("ESPN timeout")
            return {"key": key}, {"stale": False}

        adapter, _ = self.isolated_adapter(fetch)
        chunks, errors = adapter._season_scoreboard_months([
            pd.Period("2026-10"), pd.Period("2026-11")])
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].iloc[0]["key"], "202610")
        self.assertEqual(len(errors), 1)
        self.assertIn("202611", errors[0])

    def test_legacy_month_is_stale_when_shared_source_is_unavailable(self):
        adapter, sources = self.isolated_adapter(Mock(side_effect=RuntimeError("ESPN timeout")))
        sources.read_cache.return_value = ({"key": "legacy"}, {"stale": False})
        chunks, errors = adapter._season_scoreboard_months([pd.Period("2026-11")])
        sources.read_cache.assert_called_once_with("sim-finished-scoreboard-202611", 45 * 60)
        self.assertEqual(chunks[0].iloc[0]["key"], "legacy")
        self.assertEqual(errors, ["202611: zapis z pamięci"])

    def test_schedule_and_simulations_reuse_payload_with_independent_ttls(self):
        import sources
        from schedule_data import fetch_month
        from simulation_sources import _season_scoreboard_months

        payload = {"events": [{
            "id": "401910038", "date": "2026-11-24T00:30Z",
            "competitions": [{
                "status": {"type": {"completed": True}},
                "competitors": [
                    {"homeAway": side, "team": {"abbreviation": team},
                     "score": str(sum(points)), "linescores": [{"value": p} for p in points]}
                    for side, team, points in (
                        ("home", "IND", (30, 32, 31, 32)), ("away", "OKC", (29, 31, 32, 28))
                    )
                ],
            }],
        }]}
        now = datetime(2026, 11, 29, tzinfo=timezone.utc)
        periods = [pd.Period("2026-11")]
        with TemporaryDirectory() as directory, patch.object(sources, "CACHE", Path(directory)), \
             patch.object(sources, "http_json", return_value=payload) as request, \
             patch.object(sources, "now_utc", return_value=now) as clock:
            schedule, _ = fetch_month("202611")
            clock.return_value = now + timedelta(minutes=21)
            history, errors = _season_scoreboard_months(periods)
            request.assert_called_once()
            self.assertEqual(errors, [])
            self.assertEqual(schedule.iloc[0]["game_id"], history[0].iloc[0]["game_id"])
            self.assertEqual(history[0].iloc[0]["home_q4"], 32)

            fetch_month("202611")
            self.assertEqual(request.call_count, 2)
            _season_scoreboard_months(periods, refresh=True)
            self.assertEqual(request.call_count, 3)


if __name__ == "__main__":
    unittest.main()
