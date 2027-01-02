"""Only verified future fixtures and comparable final NBA totals enter Props."""
import unittest
from unittest.mock import patch

import pandas as pd

from props_matchup import context, defense_table, next_fixture
from teams import TEAM_FULL


NOW = pd.Timestamp("2026-12-26T23:00Z")


def game(n, hours, status=1, **fields):
    return dict(dict(game_id=str(n), home="BOS", away="CLE", start_utc=NOW + pd.Timedelta(hours=hours),
                     status_code=status, status="Scheduled"), **fields)


def final(points, season=2):
    sides = [dict(homeAway=side, score=str(pts),
                  statistics=[dict(name="rebounds", displayValue="40"),
                              dict(name="assists", displayValue="24"),
                              dict(name="threePointFieldGoalsMade", displayValue="10"),
                              dict(name="threePointFieldGoalsAttempted", displayValue="33")])
             for side, pts in (("home", 82), ("away", points))]
    return dict(season={"type": season}, competitions=[dict(status={"type": {"completed": True}},
                                                           competitors=sides)])


class PropsFixtureTests(unittest.TestCase):
    def test_next_confirmed_game_and_warsaw_midnight(self):
        rows = [game(1, -2), game(2, 1, 2), game(3, 1, 3), game(4, 1, status="PPD"),
                game(5, 65), game(6, 48, away="LAL"), game(7, 0)]
        result = next_fixture(rows, "BOS", NOW)
        self.assertEqual((result["opponent"], result["venue"], result["next_game"]),
                         ("LAL", "HOME", "29.12 00:00"))
        self.assertEqual(next_fixture(rows, "LAL", NOW)["venue"], "AWAY")
        self.assertIsNone(next_fixture(rows, "NYK", NOW))

    def test_allowed_not_scored_ten_most_recent_only(self):
        rows = [game(i, -i, 3) for i in range(1, 13)]
        events = {str(i): final(100+i) for i in range(1, 13)}
        events["12"] = final(250, season=1)
        table = defense_table(rows + rows, events, NOW)
        self.assertEqual(table["BOS"]["PTS"], {"avg": 106, "l10": 105.5})
        self.assertEqual(table["CLE"]["PTS"]["avg"], 82)
        self.assertEqual(table["BOS"]["PRA"]["avg"], 170)
        self.assertEqual(table["BOS"]["FG3M"]["avg"], 10)
        self.assertEqual(table["BOS"]["FG3A"]["avg"], 33)
        self.assertNotIn("MIN", table["BOS"])
        events["1"]["competitions"][0]["competitors"][1]["statistics"] = []
        self.assertIsNone(defense_table(rows, events, NOW)["BOS"]["AST"]["avg"])

    def test_rank_only_when_all_teams_available(self):
        rows = [game(i, -1, 3, home=team, away="BOS" if team!="BOS" else "CLE")
                for i, team in enumerate(TEAM_FULL)]
        events = {r["game_id"]: final(100) for r in rows}
        table = defense_table(rows, events, NOW)
        self.assertEqual(table["BOS"]["PTS"]["rank"], 1)
        self.assertEqual(table["LAL"]["PTS"]["rank"], table["UTA"]["PTS"]["rank"])
        self.assertIsNone(table["LAL"]["PTS"]["l10"])
        self.assertNotIn("rank", defense_table(rows, events, NOW, False)["BOS"]["PTS"])

    @patch("props_matchup.league")
    def test_same_fixture_after_rescheduling(self, league):
        for opponent in ("MEM", "IND"):
            league.return_value = ([game(4, 1, away=opponent, start_utc=pd.Timestamp.now(tz="UTC")+pd.Timedelta(days=1))],
                                   {opponent: {"PTS": {"avg": 103}}, "CLE": {"PTS": {"avg": 87}}})
            result = context("BOS", "2026-27")
            self.assertEqual(result["opponent"], opponent)
            self.assertEqual(result["allowed"]["PTS"]["avg"], 103)
