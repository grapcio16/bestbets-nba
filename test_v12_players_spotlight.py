"""History, identity, and single-analysis result contract for issue #221."""

from contextlib import ExitStack, contextmanager
import unittest
from unittest.mock import patch

import pandas as pd

import bestbets_custom_screen as app
from core import normalize_logs
from premium_player_stats import build_player_averages, load_verified_player_history
from prop_search import parse_prop_query
from season_props import clean_player_season, observed_hit_rates

ATHLETE = "Amari Long-Surname Montgomery"
SECOND = "Ivana Test-Smith"
ROSTER = [
    {"id": "90000001", "name": ATHLETE, "team": "BOS", "position": "SF"},
    {"id": "90000002", "name": SECOND, "team": "NYK", "position": "G"},
    {"id": "90000003", "name": "Avery Park", "team": "ATL", "position": "C"},
    {"id": "90000004", "name": "Casey River", "team": "DEN", "position": "PG"},
    {"id": "90000005", "name": "Drew West", "team": "SAC", "position": "PF"},
    {"id": "90000006", "name": "Ellis Frost", "team": "HOU", "position": "SG"},
    {"id": "90000007", "name": "Jordan Hill", "team": "PHX", "position": "F"},
]
PROVIDER_ROSTER = pd.DataFrame([
    {"PLAYER_ID": row["id"], "PLAYER_NAME": row["name"],
     "TEAM_ABBREVIATION": row["team"], "POSITION": row["position"]}
    for row in ROSTER
])
SOURCE = {"source": "Fixture ESPN · dane testowe"}
FIRST_ID = ROSTER[0]["id"]
SECOND_ID = ROSTER[1]["id"]


def season_fixture(player_id=FIRST_ID, name=ATHLETE, team="BOS", season="2026-27", *_):
    values = [None, 0, 7, None, 6, 5, 11, 3, 4, 3, 2, 10]
    rows = pd.DataFrame([
        {"PLAYER_ID": player_id, "PLAYER_NAME": name, "TEAM_ABBREVIATION": team,
         "GAME_ID": f"1{i:02}", "GAME_DATE": f"2026-11-{i + 1:02}", "MIN": "31:30",
         "PTS": 20 + i, "REB": 6, "AST": 5 if i != 3 else None,
         "FG3M": 1 if i not in (1, 3) else None, "FG3A": attempted,
         "MATCHUP": f"{team} {'@' if i % 2 else 'vs.'} ATL"}
        for i, attempted in enumerate(values)
    ])
    if player_id == SECOND_ID:
        rows = rows.drop(columns=["FG3A"])
    return rows, SOURCE


@contextmanager
def isolated_feeds():
    def history(player_id, name, team, season, nonce):
        raw, meta = season_fixture(player_id, name, team, season, nonce)
        return normalize_logs(raw), meta

    patches = {
        "screenshot_ui._safe_catalog": lambda _: (PROVIDER_ROSTER, {}),
        "screenshot_ui._cached_espn_player_season": history,
        "mvp_prop_ui.historical_espn_results": lambda *a, **k: (pd.DataFrame(), []),
        "simulation_sources.historical_espn_results": lambda *a, **k: (pd.DataFrame(), []),
        "mvp_app.get_schedule": lambda *_: (pd.DataFrame(), {}),
        "team_logos.logo_data_uri": lambda *_: "",
    }
    with ExitStack() as stack:
        for name, substitute in patches.items():
            stack.enter_context(patch(name, side_effect=substitute))
        yield


class PlayersSpotlightTests(unittest.TestCase):
    def test_language_aliases_parse_attempts_and_minutes(self):
        cases = {
            "over 3.5 3PA": ("FG3A", "OVER", 3.5),
            "over 3.5 3-point attempts": ("FG3A", "OVER", 3.5),
            "powyżej 3,5 próby rzutów trzypunktowych": ("FG3A", "OVER", 3.5),
            "poniżej 31,25 minut": ("MIN", "UNDER", 31.25),
            "under 31.25 minutes played": ("MIN", "UNDER", 31.25),
            "over 2.5 three-pointers": ("FG3M", "OVER", 2.5),
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                result = parse_prop_query(f"{ATHLETE} {query}")
                self.assertEqual(tuple(result[key] for key in ("market", "side", "line")), expected)

    def test_minutes_pra_and_threes_have_independent_samples(self):
        logs, meta = season_fixture()
        logs.loc[5, "FG3A"] = 0  # positive makes cannot exceed attempts
        logs.loc[11, "MIN"] = "30:80"  # malformed minutes
        row = build_player_averages(logs, meta)["id_rows"][FIRST_ID]
        self.assertEqual((row["games"], row["min_games"], row["min"]), (11, 11, 31.5))
        self.assertEqual(row["pra_games"], 10)
        self.assertAlmostEqual(row["pra"], 36.2)
        self.assertEqual(row["three_pa_games"], 8)
        self.assertEqual(row["three_pm_games"], 8)

    def test_minutes_and_attempts_preserve_pushes_and_zero(self):
        raw, _ = season_fixture()
        games = clean_player_season(raw, ATHLETE, "2026-27", "2026-11-29T00:00:00Z", FIRST_ID)
        three = observed_hit_rates(games, "FG3A", 3)["season"]
        self.assertEqual((three["n"], three["under"], three["push"], three["over"]), (10, 2, 2, 6))
        minutes = observed_hit_rates(games, "MIN", 31.5)["season"]
        self.assertEqual((minutes["n"], minutes["push"]), (12, 12))

    def test_research_server_contract_for_each_access_type(self):
        with isolated_feeds():
            for market, line in (("FG3A", "3"), ("MIN", "31.5")):
                with self.subTest(market=market), patch.object(app, "premium_entitled", return_value=True):
                    unrestricted = app._research(f"{ATHLETE} over {line} {market}", selected_player=ROSTER[0])
                    self.assertEqual(unrestricted["id"], FIRST_ID)
                    self.assertEqual(unrestricted["market"], market)
                    self.assertTrue(all({"FG3M", "FG3A", "MIN"}.issubset(row) for row in unrestricted["games"]))
                    self.assertIsNone(unrestricted["defense"])
                with self.subTest(free_market=market), patch.object(app, "premium_entitled", return_value=False):
                    restricted = app._research(f"{ATHLETE} under {line} {market}")
                    self.assertEqual(restricted["analysis_scope"], "single")
                    self.assertTrue(all(set(row) == {"date", "matchup", "venue", market}
                                        for row in restricted["games"]))

    def test_missing_attempts_do_not_form_a_successful_analysis(self):
        with isolated_feeds():
            for entitled in (False, True):
                with self.subTest(entitled=entitled), patch.object(app, "premium_entitled", return_value=entitled):
                    with self.assertRaisesRegex(ValueError, "Brak pełnej zweryfikowanej historii sezonu"):
                        app._research(f"{SECOND} over 3 3PA", selected_player=ROSTER[1] if entitled else None)
                    result = app._research(f"{SECOND} over 31.5 MIN", selected_player=ROSTER[1] if entitled else None)
                    self.assertEqual((result["id"], result["market"]), (SECOND_ID, "MIN"))
                    self.assertEqual([game["MIN"] for game in result["games"]], [31.5] * 12)

    def test_pinning_a_player_does_not_fall_back_to_a_different_identity(self):
        with isolated_feeds(), patch.object(app, "premium_entitled", return_value=True):
            with self.assertRaises(ValueError):
                app._research(f"{ATHLETE} over 3.5 3PA", selected_player=ROSTER[1])
            with patch("screenshot_ui._cached_espn_player_season",
                       return_value=(season_fixture("90000999")[0], SOURCE)):
                with self.assertRaises(ValueError):
                    app._research(f"{ATHLETE} over 3.5 3PA", selected_player=ROSTER[0])
            clone = PROVIDER_ROSTER.iloc[[0]].assign(PLAYER_ID="90000999")
            with patch("screenshot_ui._safe_catalog",
                       return_value=(pd.concat([PROVIDER_ROSTER, clone]), {})):
                pinned = app._research(f"{ATHLETE} over 3.5 3PA", selected_player=ROSTER[0])
                self.assertEqual(pinned["id"], FIRST_ID)

    def test_spotlight_uses_its_verified_identity(self):
        raw, _ = season_fixture()
        wrong = raw.assign(PLAYER_ID="90000999", PTS=100)
        result = load_verified_player_history(FIRST_ID, ATHLETE, "BOS", "2026-27",
                                              lambda *_: (pd.concat([raw, wrong]), SOURCE))
        self.assertEqual(list(result["id_rows"]), [FIRST_ID])
        self.assertEqual(result["id_rows"][FIRST_ID]["pts"], 25.5)


if __name__ == "__main__":
    unittest.main()
