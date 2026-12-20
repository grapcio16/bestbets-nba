"""Regression coverage for the #233 Player Props evidence contract."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import pandas as pd

from props_matchup import next_props_fixtures, opponent_context, player_h2h
from teams import TEAM_FULL

SEASON = "2026-27"
CLOCK = pd.Timestamp("2026-11-07T22:00Z")
OCT = "espn-nba-scoreboard-month-202610"
NOV = "espn-nba-scoreboard-month-202611"
BOX = "espn-final-summary-"


def fixture(gid, at, home="BOS", away="UTA", status="Scheduled", code=1):
    return {"game_id": str(gid), "start_utc": at, "home": home, "away": away,
            "status": status, "status_code": code}


def final(gid, at, home="BOS", away="UTA", scores=(110, 125), phase=2):
    return {"id": str(gid), "date": at, "season": {"year": 2027, "type": phase},
            "competitions": [{"id": str(gid), "date": at,
                              "status": {"period": 5, "type": {"completed": True, "state": "post"}},
                              "competitors": [{"homeAway": venue, "team": {"abbreviation": team}, "score": str(score)}
                                              for venue, team, score in zip(("home", "away"), (home, away), scores)]}]}


def box(event, overrides=None):
    sides = event["competitions"][0]["competitors"]
    fields = [("totalRebounds", "39"), ("assists", "23"),
              ("threePointFieldGoalsMade-threePointFieldGoalsAttempted", "12-35")]
    by_team = [dict(fields), dict(fields)]
    by_team[1].update(overrides or {})
    return {"header": deepcopy(event), "boxscore": {"teams": [
        {"team": side["team"], "statistics": [{"name": name, "displayValue": value} for name, value in stats.items()]}
        for side, stats in zip(sides, by_team)]}}


def cache(data, asof=CLOCK):
    def read(key, ttl):
        item = data.get(key)
        if item is None:
            return None, None
        payload, stamp = item if isinstance(item, tuple) else (item, asof)
        return payload, {"timestamp": stamp.isoformat(), "stale": (asof - stamp).total_seconds() > ttl}
    return read


class NextFixtureTests(unittest.TestCase):
    def test_future_warsaw_day_dst_exclusions_and_horizon(self):
        now = pd.Timestamp("2026-10-24T22:00Z")
        rows = [fixture(1, "2026-10-24T20:00Z"), fixture(2, "2026-10-25T00:30Z", status="Postponed"),
                fixture(3, "2026-10-25T00:45Z", status="Canceled"), fixture(4, "2026-10-25T01:00Z", code=2),
                fixture(5, "2026-10-25T01:10Z", code=3), fixture(6, "2026-10-25T01:30Z"),
                fixture(6, "2026-10-25T01:30Z"), fixture(7, "2026-11-20T01:00Z", "DEN", "PHX"),
                fixture(8, "2026-10-25T01:20", "DEN", "OKC"), fixture(9, "2026-10-25T01:20Z", "XXX", "PHX")]
        games = next_props_fixtures(pd.DataFrame(rows), now)
        self.assertEqual(set(games), {"UTA", "BOS"})
        self.assertEqual((games["BOS"]["game_id"], games["UTA"]["venue"], games["UTA"]["opponent"]), ("6", "away", "BOS"))
        self.assertEqual(games["BOS"]["start_utc"].tz_convert("Europe/Warsaw").strftime("%d %H:%M %z"), "25 02:30 +0100")
        self.assertEqual(next_props_fixtures(pd.DataFrame(rows), "2026-10-24"), {})

    def test_earliest_conflict_does_not_silently_select_later_game(self):
        rows = [fixture(1, "2026-11-08T01:00Z"), fixture(1, "2026-11-08T01:30Z", away="SAS"),
                fixture(2, "2026-11-10T01:00Z")]
        self.assertEqual(next_props_fixtures(pd.DataFrame(rows), CLOCK)["BOS"], {"ambiguous": True})
        rows[1] = fixture(8, "2026-11-08T01:00Z", away="DEN")
        self.assertEqual(next_props_fixtures(pd.DataFrame(rows), CLOCK)["BOS"], {"ambiguous": True})

    def test_espn_next_fixture_at_utc_month_boundary_uses_eastern_source_month(self):
        import sources

        now = pd.Timestamp("2026-12-01T00:05Z")
        early = final(65, "2026-12-01T01:00Z", home="DAL", away="BOS")
        later = final(78, "2026-12-03T00:30Z", home="BOS", away="CHA")
        for event in (early, later):
            event["competitions"][0]["status"]["type"] = {
                "name": "STATUS_SCHEDULED", "state": "pre", "completed": False,
            }
        payloads = {"202611": {"events": [early]}, "202612": {"events": [later]}}

        def load(key, url, params, **unused):
            return payloads.get(params["dates"], {"events": []}), {"stale": False}

        with patch.object(sources, "now_utc", return_value=now.to_pydatetime()), \
                patch.object(sources, "memoized_json", side_effect=load) as cached:
            strict, _ = sources.espn_schedule(preserve_conflicts=True)
            standard, _ = sources.espn_schedule()
        self.assertEqual([c.kwargs["params"]["dates"] for c in cached.call_args_list],
                         ["202611", "202612", "202612", "202701"])
        next_fixture = next_props_fixtures(strict, now)["BOS"]
        self.assertEqual(next_fixture["game_id"], "65")
        self.assertEqual(next_fixture["start_utc"], pd.Timestamp("2026-12-01T01:00Z"))
        self.assertEqual(standard["game_id"].tolist(), ["78"])

    def test_espn_ingest_keeps_conflicts_and_rejects_unknown_status_in_props_mode(self):
        from sources import parse_espn_schedule

        def pre(gid, date, away, status):
            event = final(gid, date, away=away)
            event["competitions"][0]["status"]["type"] = status
            return event

        scheduled = {"state": "pre", "name": "STATUS_SCHEDULED"}
        postponed = {"state": "pre", "name": "STATUS_POSTPONED", "shortDetail": "7:00 PM"}
        events = [pre(1, "2026-11-08T01:00Z", "UTA", scheduled),
                  pre(1, "2026-11-08T01:10Z", "SAS", scheduled),
                  pre(2, "2026-11-08T00:30Z", "UTA", postponed),
                  pre(3, "2026-11-08T00:00Z", "UTA", {})]
        default = parse_espn_schedule({"events": events})
        self.assertEqual(len(default), 3)
        strict = parse_espn_schedule({"events": events}, preserve_conflicts=True)
        self.assertEqual(len(strict), 4)
        self.assertEqual(next_props_fixtures(strict, CLOCK),
                         {"BOS": {"ambiguous": True}, "UTA": {"ambiguous": True}, "SAS": {"ambiguous": True}})


class DefenseTests(unittest.TestCase):
    def test_only_final_regular_scores_correct_side_partial_and_cutoff(self):
        event = final(40, "2026-11-04T02:00Z")
        other = final(41, "2026-11-05T02:00Z", home="NYK", away="BOS", scores=(115, 96))
        preseason = final(42, "2026-10-09T02:00Z", phase=1)
        future = final(43, "2026-11-08T02:00Z")
        data = {NOV: {"events": [event, event, other, future]}, OCT: {"events": [preseason]},
                BOX + "40": box(event, {"assists": None}),
                BOX + "41": (box(other), CLOCK + pd.Timedelta(seconds=1))}
        context = opponent_context("BOS", SEASON, CLOCK, cache(data))
        stat = context["markets"]
        self.assertEqual((stat["PTS"]["n"], stat["PTS"]["season"]), (2, 120))
        self.assertEqual((stat["REB"]["n"], stat["REB"]["season"], stat["REB"]["coverage"]), (1, 39, "partial"))
        self.assertEqual((stat["FG3M"]["season"], stat["FG3A"]["season"]), (12, 35))
        self.assertIsNone(stat["AST"]["season"])
        self.assertIsNone(stat["PRA"]["season"])
        self.assertIsNone(stat["PTS"]["rank"])
        self.assertEqual(stat["MIN"]["status"], "not_applicable")
        self.assertEqual(context["overtime"], "included_per_game")
        data[BOX + "40"] = box(event)
        self.assertEqual(opponent_context("BOS", SEASON, CLOCK, cache(data))["markets"]["PRA"]["season"], 187)

    def test_last10_keeps_missing_recent_games_and_rejects_conflicting_metrics(self):
        events = [final(i, f"2026-10-{i+19:02d}T00:00Z") for i in range(1, 12)]
        data = {OCT: {"events": events}, BOX + "1": box(events[0]), BOX + "11": box(events[-1]),
                "bb-free-final-summary-v1-11": box(events[-1], {"totalRebounds": "59"})}
        stat = opponent_context("BOS", SEASON, CLOCK, cache(data))["markets"]
        self.assertEqual((stat["REB"]["n"], stat["REB"]["last10_n"], stat["REB"]["last10"]), (1, 0, None))
        self.assertEqual((stat["AST"]["n"], stat["AST"]["last10_n"], stat["PRA"]["n"]), (2, 1, 1))

    def test_rank_requires_all_teams_fresh_comparable_ten_games(self):
        teams = list(TEAM_FULL)
        events = [final(day * 100 + i, f"2026-10-{day+19:02d}T00:00Z", teams[i], teams[i + 1], (104, 108 + i))
                  for day in range(1, 11) for i in range(0, len(teams), 2)]
        nov = final(1501, "2026-11-06T00:00Z", teams[0], teams[1], (104, 109))
        data = {OCT: {"events": events}, NOV: {"events": [nov]}}
        stats = opponent_context(teams[0], SEASON, CLOCK, cache(data))["markets"]
        self.assertEqual(stats["PTS"]["rank"], {"position": 16, "teams": 30, "games_per_team": 10,
                                                 "direction": "fewest_allowed_first", "band": "neutral",
                                                 "rules_version": 1})
        self.assertEqual(stats["PTS"]["last10_n"], 10)
        previous = CLOCK - pd.Timedelta(hours=2)
        data[OCT] = ({"events": events}, previous)
        stats = opponent_context(teams[0], SEASON, CLOCK, cache(data))["markets"]
        self.assertEqual(stats["PTS"]["coverage"], "partial")
        self.assertIsNone(stats["PTS"]["rank"])
        data[OCT] = {"events": events[:-1]}
        self.assertIsNone(opponent_context(teams[0], SEASON, CLOCK, cache(data))["markets"]["PTS"]["rank"])

    def test_box_market_ranks_use_shared_verified_last10_only(self):
        teams = list(TEAM_FULL)
        old = final(100, "2026-10-20T00:00Z", teams[0], teams[1])
        november = final(200, "2026-11-20T00:00Z", teams[0], teams[1])
        november["competitions"][0]["status"]["type"] = {"completed": False, "state": "pre"}
        data = {OCT: {"events": [old]}, NOV: {"events": [november]}}
        for day in range(1, 11):
            for i in range(0, len(teams), 2):
                gid = day * 1000 + i
                event = final(gid, f"2026-10-{day+20:02d}T00:00Z", teams[i], teams[i + 1],
                              (103, 111 + i))
                data[OCT]["events"].append(event)
                data[BOX + str(gid)] = box(event, {
                    "totalRebounds": 25 + i,
                    "assists": 10 + i // 2,
                    "threePointFieldGoalsMade-threePointFieldGoalsAttempted": f"8-{20 + i}",
                })

        read = cache(data)
        reads = []

        def counted_read(key, ttl):
            reads.append(key)
            return read(key, ttl)

        with patch("espn_player_data._obtain_final_boxscore") as fetch:
            profile = opponent_context(teams[0], SEASON, CLOCK, counted_read)["markets"]
        fetch.assert_not_called()
        self.assertEqual(len(reads), len(set(reads)))
        self.assertLessEqual(sum(key.startswith(BOX) for key in reads), 151)
        for market in ("PTS", "REB", "AST", "FG3M", "FG3A", "PRA"):
            self.assertEqual(profile[market]["rank"]["teams"], 30)
            self.assertEqual(profile[market]["rank"]["games_per_team"], 10)
            self.assertEqual(profile[market]["last10_n"], 10)
        self.assertEqual((profile["REB"]["rank"]["position"], profile["REB"]["rank"]["band"]), (1, "difficult"))
        self.assertEqual((profile["FG3M"]["rank"]["position"], profile["FG3M"]["rank"]["band"]), (1, "neutral"))
        self.assertEqual((profile["FG3A"]["season"], profile["FG3A"]["last10"], profile["FG3A"]["n"]),
                         (20, 20, 10))
        self.assertIsNone(profile["MIN"]["rank"])

        # A discrepancy outside the requested team's own history removes
        # the affected market and PRA while the independent 3PA rank survives.
        other_event = data[OCT]["events"][-1]
        other_key = BOX + other_event["id"]
        data["bb-free-final-summary-v1-" + other_event["id"]] = deepcopy(data[other_key])
        disagreement = data["bb-free-final-summary-v1-" + other_event["id"]]["boxscore"]["teams"][1]["statistics"]
        disagreement[0]["displayValue"] = "59"
        profile = opponent_context(teams[0], SEASON, CLOCK, cache(data))["markets"]
        self.assertIsNone(profile["REB"]["rank"])
        self.assertIsNone(profile["PRA"]["rank"])
        self.assertEqual(profile["REB"]["last10_n"], 10)
        self.assertIsNotNone(profile["AST"]["rank"])
        self.assertIsNotNone(profile["FG3A"]["rank"])
        del data["bb-free-final-summary-v1-" + other_event["id"]]
        data[other_key] = (data[other_key], CLOCK + pd.Timedelta(seconds=1))
        profile = opponent_context(teams[0], SEASON, CLOCK, cache(data))["markets"]
        self.assertTrue(all(profile[market]["rank"] is None for market in ("REB", "AST", "FG3M", "FG3A", "PRA")))
        self.assertIsNotNone(profile["PTS"]["rank"])

    def test_entitled_live_warmup_is_bounded_and_uses_shared_keys(self):
        events = [final(i, f"2026-11-0{i}T00:00Z") for i in range(1, 7)]
        data = {NOV: {"events": events}, BOX + "6": box(events[-1])}
        read = cache(data)
        def load(game):
            key = game["game_id"]
            data[BOX + key] = (box(events[int(key) - 1]), CLOCK + pd.Timedelta(seconds=1))
        with patch("espn_player_data._obtain_final_boxscore", side_effect=load) as obtain:
            self.assertEqual(opponent_context("BOS", SEASON, CLOCK, read)["markets"]["FG3A"]["n"], 1)
            obtain.assert_not_called()
            with patch("props_matchup.pd.Timestamp", wraps=pd.Timestamp) as timestamp:
                timestamp.now.return_value = CLOCK + pd.Timedelta(seconds=2)
                warmed = opponent_context("BOS", SEASON, CLOCK, read, warm=True)
            self.assertEqual(warmed["markets"]["FG3A"]["n"], 4)
            self.assertCountEqual([call.args[0]["game_id"] for call in obtain.call_args_list], ["3", "4", "5"])
            opponent_context("BOS", SEASON, CLOCK, read, warm=True)
            self.assertEqual(obtain.call_count, 3)


class H2HTests(unittest.TestCase):
    def test_only_verified_appearances_and_markets_with_observations(self):
        valid = {"PLAYER_ID": "120", "GAME_DATE": "2026-11-03T02:00Z", "GAME_ID": "1",
                 "OPPONENT": "UTAH", "MATCHUP": "BOS @ UTA", "MIN": 32.5, "PTS": 18,
                 "REB": 3, "AST": 1, "FG3M": 0}
        rows = [valid, valid, {**valid, "GAME_ID": "2", "OPPONENT": None, "FG3A": 4},
                {**valid, "GAME_ID": "3", "PLAYER_ID": "121"}, {**valid, "GAME_ID": "4", "MIN": 0},
                {**valid, "GAME_ID": "5", "GAME_DATE": CLOCK.isoformat()},
                {**valid, "GAME_ID": "6", "GAME_DATE": "2026-04-02T02:00Z"},
                {**valid, "GAME_ID": "7"}, {**valid, "GAME_ID": "7", "PTS": 10}]
        result = player_h2h(pd.DataFrame(rows), "120", "UTA", SEASON, CLOCK)
        self.assertEqual([entry["value"] for entry in result["PRA"]["games"]], [22, 22])
        self.assertEqual([entry["value"] for entry in result["FG3M"]["games"]], [0, 0])
        self.assertEqual([entry["value"] for entry in result["FG3A"]["games"]], [4])
        self.assertEqual([entry["value"] for entry in result["MIN"]["games"]], [32.5, 32.5])


class SearchIntegrationTests(unittest.TestCase):
    def test_card_preserves_exact_utc_and_displays_preferred_local_zone(self):
        from zoneinfo import ZoneInfo
        from bestbets_custom_screen import _research

        roster = pd.DataFrame([{"PLAYER_NAME": "A Player", "PLAYER_ID": "20", "TEAM_ABBREVIATION": "BOS"}])
        logs = pd.DataFrame([{"PLAYER_NAME": "A Player", "PLAYER_ID": "20", "GAME_ID": "12",
                             "GAME_DATE": "2026-11-05T02:00Z", "MATCHUP": "BOS @ UTA", "OPPONENT": "UTA",
                             "PTS": 10, "REB": 3, "AST": 2, "FG3M": 0, "MIN": 21}])
        table = pd.DataFrame([{"Zawodnik": "A Player", "Drużyna": "BOS", "_espn_id": "20",
                              "Występy sezon": 1, "Rynek": "PTS", "Linia": 10, "Wybór": "OVER"}])
        event = {"game_id": "11", "provider": "ESPN", "opponent": "UTA", "venue": "home",
                 "start_utc": "2026-11-08T02:15:00Z", "asof_utc": CLOCK.isoformat(),
                 "defense_context": {"markets": {"PTS": {"season": 109}}}}
        with patch("screenshot_ui._safe_catalog", return_value=(roster, {})), \
                patch("mvp_prop_ui._run_research", return_value=(table, {"aplayer": logs}, {"BOS": event}, [])), \
                patch("mvp_app._zone", return_value=ZoneInfo("America/Los_Angeles")), \
                patch("team_logos.logo_data_uri", return_value=""), \
                patch("bestbets_custom_screen.premium_entitled", return_value=False):
            result = _research("A Player over 10 points")
        self.assertEqual(result["next_game"], "07.11 18:15")
        self.assertEqual(result["next_fixture"]["start_utc"], "2026-11-08T02:15:00+00:00")
        self.assertEqual(result["next_fixture"]["simulation_game_id"], "11")
        self.assertEqual(result["matchup_context"], {})
        self.assertIsNone(result["defense"])

    def test_tomorrow_for_props_requires_verified_roster_and_entitlement_for_data(self):
        from mvp_prop_ui import _run_research

        clock = pd.Timestamp.now(tz="UTC")
        tomorrow = clock.normalize() + pd.Timedelta(days=1, hours=4)
        frame = pd.DataFrame([fixture(11, tomorrow)])
        offers = pd.DataFrame([{"Zawodnik": "A Player", "_id": "20", "_team": "BOS", "Dopasowanie": "exact", "Kierunek": "OVER"}])
        identity = {"aplayer": {"id": "20", "team": "BOS"}}
        schedule = lambda nonce: (frame, {"source": "ESPN — terminarz zastępczy", "stale": False})
        day = clock.tz_convert("Europe/Warsaw").date()
        response = lambda *args: pd.DataFrame({"Zawodnik": ["A Player"]})
        with patch("mvp_prop_ui._load_full_season", return_value=({}, identity, {})) as roster, \
                patch("mvp_prop_ui.analyze_season_offers", side_effect=response), \
                patch("mvp_prop_ui.historical_espn_results", return_value=(pd.DataFrame(), "partial")), \
                patch("props_matchup.opponent_context", return_value={"markets": {"PTS": {"n": 2}}}) as context:
            args = (offers, SEASON, 0, day, "Europe/Warsaw", schedule, None)
            self.assertEqual(_run_research(*args)[2], {})
            event = _run_research(*args, nearest_props=True)[2]["BOS"]
            self.assertEqual(event["opponent"], "UTA")
            self.assertEqual(event["defense_context"], {})
            context.assert_not_called()
            premium = _run_research(*args, nearest_props=True, include_matchup_context=True)[2]["BOS"]
            self.assertEqual(premium["defense_context"]["markets"]["PTS"]["n"], 2)
            context.assert_called_once()
            roster.return_value = ({}, identity, {"stale_teams": ["BOS"]})
            self.assertEqual(_run_research(*args, nearest_props=True)[2], {})
            roster.return_value = ({}, {"aplayer": {"id": "20", "team": "UTA"}}, {})
            self.assertEqual(_run_research(*args, nearest_props=True)[2], {})
            roster.return_value = ({}, identity, {})
            stale = args[:5] + (lambda _: (frame, {"source": "ESPN", "stale": True}), None)
            self.assertEqual(_run_research(*stale, nearest_props=True)[2], {})
