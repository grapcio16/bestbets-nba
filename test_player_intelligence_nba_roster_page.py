"""Verify roster evidence without network access or fixture availability guesses."""
from hashlib import sha256
import json
from unittest import TestCase

from player_intelligence.nba_roster_page import confirm_pregame_fixture, observe_team_page
from player_intelligence.pregame_snapshot import build_snapshot


AWAY = ("DEN", 1610612743, "nuggets")
HOME = ("PHI", 1610612755, "sixers")
GAME = "0022600328"
TIP = "2026-12-03T00:00:00Z"
OBSERVED = "2026-12-02T16:00:00Z"
CUTOFF = "2026-12-02T18:00:00Z"


def team_page(team):
    code, tid, slug = team
    nba_team = {
        "id": str(tid),
        "slug": slug,
        "info": {"TEAM_ID": tid, "TEAM_ABBREVIATION": code, "SEASON_YEAR": "2026-27"},
        "scheduleSeason": "2026-27",
        "roster": [{"TeamID": tid, "SEASON": "2026", "LeagueID": "00", "PLAYER": "Test Person",
                    "PLAYER_ID": tid * 10 + i, "SUPPLEMENTAL_STATUS": 1} for i in range(5)],
        "schedule": [{"gameId": GAME, "gameDateTimeUTC": TIP, "gameStatus": 1, "postponedStatus": "N",
                      "ifNecessary": "false", "awayTeam": {"teamTricode": AWAY[0], "teamId": AWAY[1]},
                      "homeTeam": {"teamTricode": HOME[0], "teamId": HOME[1]}}],
    }
    payload = {"page": "/team/[...props]", "query": {"props": [str(tid), slug, "roster"]},
               "props": {"pageProps": {"team": nba_team}}}
    return payload, nba_team


def html(payload):
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script>'.encode()


def observe(team, payload=None, *, observed=OBSERVED):
    raw = html(payload if payload is not None else team_page(team)[0])
    return observe_team_page(raw, team=team[0], team_id=team[1], game_id=GAME, observed_at=observed)


class RosterPageTests(TestCase):
    def test_observations_confirm_fixture_but_cannot_assert_eligible_roster(self):
        den, phi = observe(AWAY), observe(HOME)
        self.assertEqual(len(den.players), 5)
        self.assertTrue(all(pid.startswith("nba:") for pid, _ in den.players))
        digest = sha256(html(team_page(AWAY)[0])).hexdigest()
        self.assertTrue(den.source_ref.endswith(digest))
        self.assertFalse(hasattr(den, "published_at"))
        fixture = confirm_pregame_fixture(phi, den, asof=CUTOFF)
        self.assertEqual((fixture["game_id"], fixture["away"], fixture["home"]), (GAME, "DEN", "PHI"))
        self.assertEqual(fixture["schedule_evidence"]["DEN"]["ref"], den.source_ref)
        with self.assertRaisesRegex(ValueError, "complete verified team roster"):
            build_snapshot(fixture=fixture, asof=CUTOFF, rosters={"DEN": vars(den), "PHI": vars(phi)}, reports=[])

    def test_duplicate_player_foreign_team_or_wrong_season_rejected(self):
        for field, value in (("TeamID", HOME[1]), ("SEASON", "2025"), ("PLAYER_ID", AWAY[1] * 10)):
            with self.subTest(field=field):
                payload, team = team_page(AWAY)
                team["roster"][1][field] = value
                with self.assertRaises(ValueError):
                    observe(AWAY, payload)

    def test_two_pages_disagree_on_start_or_sides(self):
        for variant in ("tipoff", "sides"):
            with self.subTest(variant=variant):
                payload, team = team_page(AWAY)
                game = team["schedule"][0]
                if variant == "tipoff":
                    game["gameDateTimeUTC"] = "2026-12-03T01:00:00Z"
                else:
                    game["homeTeam"], game["awayTeam"] = game["awayTeam"], game["homeTeam"]
                with self.assertRaisesRegex(ValueError, "disagree"):
                    confirm_pregame_fixture(observe(AWAY, payload), observe(HOME), asof=CUTOFF)

    def test_same_player_on_two_teams_blocks_transfer_conflict(self):
        payload, team = team_page(HOME)
        team["roster"][0]["PLAYER_ID"] = AWAY[1] * 10
        with self.assertRaisesRegex(ValueError, "both teams"):
            confirm_pregame_fixture(observe(AWAY), observe(HOME, payload), asof=CUTOFF)

    def test_cutoff_timing_and_schedule_status_fail_closed(self):
        for observed in ("2026-12-01T16:00:00Z", "2026-12-02T18:01:00Z"):
            with self.subTest(observed=observed):
                with self.assertRaisesRegex(ValueError, "stale or after cutoff"):
                    confirm_pregame_fixture(observe(AWAY, observed=observed), observe(HOME), asof=CUTOFF)
        with self.assertRaisesRegex(ValueError, "expired"):
            confirm_pregame_fixture(observe(AWAY), observe(HOME), asof="2026-12-02T23:45:00Z")
        for field, value in (("postponedStatus", "Y"), ("gameStatus", 3), ("ifNecessary", "true")):
            with self.subTest(field=field):
                payload, team = team_page(AWAY)
                team["schedule"][0][field] = value
                with self.assertRaisesRegex(ValueError, "not scheduled"):
                    observe(AWAY, payload)
        with self.assertRaisesRegex(ValueError, "not scheduled"):
            observe(AWAY, observed=TIP)
