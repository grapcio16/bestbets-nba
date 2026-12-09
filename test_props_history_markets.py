"""Offline coverage of the historical 3PA and MIN Props queries."""

from contextlib import ExitStack, contextmanager
import unittest
from unittest.mock import patch

import pandas as pd

from core import STAT_NAMES, normalize_logs
from espn_player_data import minutes
from prop_search import parse_prop_query
from season_props import clean_player_season, observed_hit_rates

NAME = "Fixture Athlete"
ATHLETE_ID = "90000001"
TEAM = "BOS"
SOURCE = "Fixture ESPN (synthetic)"


def season_fixture():
    return pd.DataFrame([
        {"PLAYER_ID": ATHLETE_ID, "PLAYER_NAME": NAME, "TEAM_ABBREVIATION": TEAM,
         "GAME_ID": str(990000 + day), "GAME_DATE": f"2026-11-{day:02}",
         "MIN": duration, "PTS": 19 + day, "REB": 6, "AST": 5,
         "FG3M": makes, "FG3A": attempts,
         "MATCHUP": f"{TEAM} {'@' if day % 2 == 0 else 'vs.'} ATL"}
        for day, duration, makes, attempts in (
            (2, "31:30", 0, 0), (3, "28:15", 2, None), (4, "29:30", 2, 1),
            (5, "33:15", 1, 3), (6, "31:60", 0, 0), (7, "00:00", 0, 0),
        )
    ])


@contextmanager
def isolated_history(*, includes_attempts=True):
    raw = season_fixture()
    if not includes_attempts:
        raw = raw.drop(columns="FG3A")
    catalog = pd.DataFrame([{"PLAYER_ID": ATHLETE_ID, "PLAYER_NAME": NAME,
                             "TEAM_ABBREVIATION": TEAM, "POSITION": "SF"}])
    substitutions = {
        "screenshot_ui._safe_catalog": lambda _nonce: (catalog, {}),
        "screenshot_ui._cached_espn_player_season": lambda *_: (normalize_logs(raw), {"source": SOURCE}),
        "mvp_prop_ui.historical_espn_results": lambda *_, **__: (pd.DataFrame(), []),
        "simulation_sources.historical_espn_results": lambda *_, **__: (pd.DataFrame(), []),
        "sources.schedule": lambda *_, **__: (pd.DataFrame(), {}),
        "mvp_app._zone": lambda: "Europe/Warsaw",
        "bestbets_custom_screen.premium_entitled": lambda: False,
        "team_logos.logo_data_uri": lambda *_: "",
    }
    with ExitStack() as stack:
        for target, substitute in substitutions.items():
            stack.enter_context(patch(target, side_effect=substitute))
        from bestbets_custom_screen import st
        stack.enter_context(patch.object(st, "session_state", {}))
        yield


class HistoryMarketTests(unittest.TestCase):
    def test_query_aliases_keep_made_attempted_and_minutes_separate(self):
        cases = {"over 0.5 3PA": ("FG3A", "OVER", 0.5),
                 "under 3.5 three-point attempts": ("FG3A", "UNDER", 3.5),
                 "powyżej 3,5 próby za trzy": ("FG3A", "OVER", 3.5),
                 "over 1.5 three-pointers": ("FG3M", "OVER", 1.5),
                 "poniżej 31,25 minut": ("MIN", "UNDER", 31.25)}
        for query, answer in cases.items():
            with self.subTest(query=query):
                parsed = parse_prop_query(f"{NAME} {query}")
                self.assertEqual((parsed["market"], parsed["side"], parsed["line"]), answer)
        self.assertTrue({"FG3A", "MIN"}.isdisjoint(STAT_NAMES))

    def test_statistics_use_only_observed_valid_games_and_keep_pushes(self):
        self.assertEqual(minutes("31:30"), 31.5)
        self.assertIsNone(minutes("31:60"))
        self.assertIsNone(minutes("nan"))
        history = clean_player_season(season_fixture(), NAME, "2026-27",
                                      "2026-11-06T00:00:00Z", ATHLETE_ID)
        self.assertEqual(history["MIN"].tolist(), [31.5, 28.25, 29.5, 33.25])
        self.assertEqual(history["FG3A"].dropna().tolist(), [0, 3])
        attempts = observed_hit_rates(history, "FG3A", 3)["season"]
        duration = observed_hit_rates(history, "MIN", 31.5)["season"]
        self.assertEqual((attempts["n"], attempts["over"], attempts["under"], attempts["push"]), (2, 0, 1, 1))
        self.assertEqual((duration["n"], duration["over"], duration["under"], duration["push"]), (4, 1, 2, 1))

    def test_reference_props_server_returns_fractional_minutes_and_missing_attempts(self):
        from bestbets_custom_screen import _research

        with isolated_history():
            attempts = _research(f"{NAME} over 3 3PA")
            duration = _research(f"{NAME} under 31.25 MIN")
        self.assertEqual(attempts["market"], "FG3A")
        self.assertEqual([row["FG3A"] for row in attempts["games"]], [0, None, None, 3])
        self.assertEqual(duration["market"], "MIN")
        self.assertEqual(duration["line"], 31.25)
        self.assertEqual([row["MIN"] for row in duration["games"]], [31.5, 28.25, 29.5, 33.25])
        self.assertIsNone(duration["defense"])
        with isolated_history(includes_attempts=False):
            with self.assertRaisesRegex(ValueError, "Brak pełnej zweryfikowanej historii sezonu"):
                _research(f"{NAME} over 3 3PA")
            self.assertEqual(_research(f"{NAME} over 31 MIN")["market"], "MIN")


if __name__ == "__main__":
    unittest.main()
