"""Deterministic tests for free on-demand ESPN schedule details."""
from __future__ import annotations
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bestbets_schedule_details import (
    parse_game_details, load_game_details, _verified_schedule_event,
    _periods_from_plays, _verified_scoreboard_quarters, fetch_game_history,
    load_scheduled_game_history,
)

EVENT = "4018100123"


def sample():
    def competitor(code, side, score1, score2):
        return {"homeAway": side, "team": {"abbreviation": code},
                "linescores": [{"value":score1}, {"value":score2}]}

    def stats(code, pct, assists):
        return {"team": {"abbreviation":code}, "statistics":[
            {"name":"fieldGoalPct", "displayValue": str(pct)},
            {"name":"threePointFieldGoalPct", "displayValue":"38.5"},
            {"name":"totalRebounds", "displayValue":"42"},
            {"name":"assists", "displayValue":str(assists)},
            {"name":"totalTurnovers", "displayValue":"11"}
        ]}

    def player(code, name, pts, reb, ast):
        return {"team":{"abbreviation":code}, "statistics":[{
            "labels":["MIN","FG","3PT","REB","AST","PTS"],
            "athletes":[{"athlete":{"id":"1354","displayName":name},
                         "stats":["32","8-16","3-7",str(reb),str(ast),str(pts)]}]
        }]}

    return {"header":{"id":EVENT,"competitions":[{
        "id":EVENT,"date":"2026-11-21T01:00:00Z",
        "competitors":[competitor("BOS","home",29,33),competitor("NY","away",26,28)]
    }]}, "boxscore":{
        "teams":[stats("BOS",49.5,27),stats("NY",45.1,21)],
        "players":[player("BOS","Demo Starter",26,8,4),
                   player("NY","Demo Visitor",22,7,5)]
    }}


def complete_boxscore():
    payload = sample()
    comp = payload["header"]["competitions"][0]
    comp["status"] = {"type": {"completed": True, "state": "post"}}
    for index, (competitor, team, players) in enumerate(zip(
            comp["competitors"], payload["boxscore"]["teams"], payload["boxscore"]["players"])):
        points = [21 + index, 21 + index, 20, 19, 18]
        rebounds = [4, 7, 9, 9, 2]
        assists = [8, 2, 3, 8, 5]
        competitor["score"] = str(sum(points))
        competitor["linescores"] = [{"value": value} for value in (25, 25, 25, sum(points) - 75)]
        team["statistics"][2]["displayValue"] = str(sum(rebounds))
        team["statistics"][3]["displayValue"] = str(sum(assists))
        players["statistics"][0]["athletes"] = [
            {"athlete": {"id": str(20 + index * 10 - offset), "displayName": f"Player {index}-{offset}"},
             "stats": ["48", "4-10", "0-0", str(reb), str(ast), str(pts)]}
            for offset, (pts, reb, ast) in enumerate(zip(points, rebounds, assists))
        ]
    return payload


class ScheduleDetailsTests(unittest.TestCase):
    def test_quarters_team_stats_and_players_from_verified_summary(self):
        result = parse_game_details(sample(),EVENT,"NYK","BOS")
        self.assertEqual(result["quarters"], [
            {"period":"Q1","away":26,"home":29},
            {"period":"Q2","away":28,"home":33}
        ])
        self.assertEqual(result["team_stats"][0], {"label":"Celne z gry %","away":"45.1%","home":"49.5%"})
        self.assertEqual(result["leaders"]["home"][0]["name"],"Demo Starter")
        self.assertEqual(result["leaders"]["away"][0]["pts"],22)
        self.assertEqual(result["leaders"]["away"][0]["reb"],7)

    def test_final_leaders_per_team_and_market_preserve_all_ties_and_ids(self):
        result = parse_game_details(complete_boxscore(), EVENT, "NYK", "BOS")
        expected = {"home": {"PTS": (21, ["19", "20"]), "REB": (9, ["17", "18"]), "AST": (8, ["17", "20"])},
                    "away": {"PTS": (22, ["29", "30"]), "REB": (9, ["27", "28"]), "AST": (8, ["27", "30"])}}
        for side, markets in expected.items():
            for market, (value, ids) in markets.items():
                with self.subTest(side=side, market=market):
                    rank = result["leaders_by_market"][side][market]
                    self.assertEqual(rank["status"], "verified")
                    self.assertEqual([p["athlete_id"] for p in rank["players"]], ids)
                    self.assertTrue(all(p["value"] == value and p["team"] == result[side] and p["name"]
                                        for p in rank["players"]))

    def test_missing_or_unreconciled_totals_only_withhold_affected_markets(self):
        payload = complete_boxscore()
        payload["boxscore"]["teams"][0]["statistics"][2]["displayValue"] = "31.01"
        del payload["boxscore"]["teams"][0]["statistics"][3]
        leaders = parse_game_details(payload, EVENT, "NYK", "BOS")["leaders_by_market"]
        self.assertEqual(leaders["home"]["PTS"]["status"], "verified")
        for market in ("REB", "AST"):
            self.assertEqual(leaders["home"][market], {"status": "unavailable", "players": []})
        self.assertTrue(all(rank["status"] == "verified" for rank in leaders["away"].values()))

    def test_unparsed_appearance_blocks_only_its_team_while_confirmed_dnps_are_ignored(self):
        payload = complete_boxscore()
        group = payload["boxscore"]["players"][0]["statistics"][0]
        group["athletes"].extend([
            {"athlete": {"id": "7"}, "didNotPlay": True},
            {"athlete": {"id": "8"}, "didNotPlay": False, "reason": "COACH'S DECISION",
             "stats": ["0", "0-0", "0-0", "0", "0", "0"]},
        ])
        leaders = parse_game_details(payload, EVENT, "NYK", "BOS")["leaders_by_market"]
        self.assertEqual(leaders["home"]["AST"]["status"], "verified")
        group["athletes"][-1]["reason"] = ""
        leaders = parse_game_details(payload, EVENT, "NYK", "BOS")["leaders_by_market"]
        self.assertTrue(all(rank["status"] == "unavailable" for rank in leaders["home"].values()))
        self.assertEqual(leaders["away"]["AST"]["status"], "verified")

    def test_invalid_final_score_or_cross_team_id_blocks_rankings(self):
        for invalid_evidence in ("score", "identity"):
            with self.subTest(invalid_evidence=invalid_evidence):
                payload = complete_boxscore()
                if invalid_evidence == "score":
                    payload["header"]["competitions"][0]["competitors"][0].pop("score")
                else:
                    payload["boxscore"]["players"][1]["statistics"][0]["athletes"][0]["athlete"]["id"] = "20"
                leaders = parse_game_details(payload, EVENT, "NYK", "BOS")["leaders_by_market"]
                self.assertTrue(all(rank["status"] == "unavailable" for side in leaders.values()
                                    for rank in side.values()))

    def test_live_and_scheduled_details_do_not_claim_final_leaders(self):
        payload = complete_boxscore()
        payload["header"]["competitions"][0]["status"]["type"] = {"completed": False, "state": "in"}
        live = parse_game_details(payload, EVENT, "NYK", "BOS")
        self.assertTrue(live["leaders"]["away"])
        with patch("bestbets_schedule_details.fetch_game_history", return_value={}):
            scheduled = load_scheduled_game_history(EVENT, "NYK", "BOS", "2026-11-21T01:00:00Z")
        self.assertEqual(live["leaders_by_market"], scheduled["leaders_by_market"])
        self.assertTrue(all(rank == {"status": "not_final", "players": []}
                            for side in scheduled["leaders_by_market"].values() for rank in side.values()))

    def test_rejects_mismatched_id_and_teams(self):
        wrong=sample()
        wrong["header"]["id"]="4018999999"
        with self.assertRaises(ValueError):
            parse_game_details(wrong,EVENT,"NYK","BOS")
        with self.assertRaises(ValueError):
            parse_game_details(sample(),EVENT,"BOS","NYK")

    def test_espn_utah_aliases_keep_verified_details_on_either_side(self):
        for code in ("UTAH", "UT"):
            for index, side, away, home in ((0, "home", "NYK", "UTA"), (1, "away", "UTA", "BOS")):
                with self.subTest(code=code, side=side):
                    raw = sample()
                    competitors = raw["header"]["competitions"][0]["competitors"]
                    competitors[index]["team"]["abbreviation"] = code
                    for key in ("teams", "players"):
                        raw["boxscore"][key][index]["team"]["abbreviation"] = code

                    result = parse_game_details(raw, EVENT, away, home)

                    self.assertEqual(result[side], "UTA")
                    self.assertEqual(len(result["quarters"]), 2)
                    self.assertTrue(result["team_stats"])
                    self.assertTrue(result["leaders"][side])

    def test_absent_details_are_not_invented(self):
        src=sample()
        src["boxscore"]={}
        for competitor in src["header"]["competitions"][0]["competitors"]:
            competitor.pop("linescores")
        parsed=parse_game_details(src,EVENT,"NYK","BOS")
        self.assertEqual(parsed["quarters"],[])
        self.assertEqual(parsed["team_stats"],[])
        self.assertEqual(parsed["leaders"],{"away":[],"home":[]})

    def test_only_known_event_types_can_fetch(self):
        for invalid in ("../sample","abc", "4018;1", "4018100123456789"):
            with self.assertRaises(ValueError):
                load_game_details(invalid,"NYK","BOS","final")
        with self.assertRaises(ValueError):
            load_game_details(EVENT,"NYK","BOS","scheduled")

    def test_single_cached_summary_request_for_verified_game(self):
        with patch("bestbets_schedule_details.fetch_game_history",return_value={"h2h":[],"recent":{},"coverage":[],"error":""}), \
             patch("sources.memoized_json",return_value=(complete_boxscore(),{"stale":False})) as fetch:
            result=load_game_details(EVENT,"NYK","BOS","final")
        self.assertEqual(result["id"],EVENT)
        self.assertFalse(result["stale"])
        self.assertEqual(result["leaders_by_market"]["away"]["REB"]["status"], "verified")
        self.assertEqual(fetch.call_count,1)
        self.assertEqual(fetch.call_args.kwargs["params"],{"event":EVENT})

    def test_play_by_play_running_scores_are_converted_to_quarter_points(self):
        raw={"plays":[
            {"period":{"number":1},"awayScore":12,"homeScore":10},
            {"period":{"number":1},"awayScore":24,"homeScore":22},
            {"period":{"number":2},"awayScore":28,"homeScore":29},
            {"period":{"number":2},"awayScore":48,"homeScore":51},
        ]}
        self.assertEqual(_periods_from_plays(raw),[
            {"period":"Q1","away":24,"home":22},
            {"period":"Q2","away":24,"home":29},
        ])

    def test_quarters_use_plays_when_summary_competitors_lack_linescores(self):
        raw=sample()
        for row in raw["header"]["competitions"][0]["competitors"]:
            row.pop("linescores")
        raw["plays"]=[
            {"period":{"number":1},"awayScore":26,"homeScore":29},
            {"period":{"number":2},"awayScore":54,"homeScore":62},
        ]
        self.assertEqual(parse_game_details(raw,EVENT,"NYK","BOS")["quarters"],[
            {"period":"Q1","away":26,"home":29},
            {"period":"Q2","away":28,"home":33},
        ])

    def test_final_disagrees_with_plays_or_partial_linescores(self):
        raw = sample()
        comp = raw["header"]["competitions"][0]
        comp["status"] = {"type": {"completed": True, "state": "post"}}
        for row, total in zip(comp["competitors"], (120, 104)):
            row["score"] = str(total)
        raw["plays"] = [{"period": i, "awayScore": 26 * i, "homeScore": 30 * i}
                        for i in range(1, 4)]
        self.assertEqual(parse_game_details(raw, EVENT, "NYK", "BOS")["quarters"], [])
        raw["plays"].append({"period": 4, "awayScore": 103, "homeScore": 120})
        self.assertEqual(parse_game_details(raw, EVENT, "NYK", "BOS")["quarters"], [])
        raw["plays"][-1]["awayScore"] = 104
        self.assertEqual(len(parse_game_details(raw, EVENT, "NYK", "BOS")["quarters"]), 4)

    def test_game_center_revalidates_a_shared_pregame_scoreboard(self):
        import sources

        summary = sample()
        comp = summary["header"]["competitions"][0]
        comp["status"] = {"type": {"completed": True, "state": "post"}}
        for row, total in zip(comp["competitors"], (120, 104)):
            row["score"] = str(total)
            row.pop("linescores")
        scoreboard = {"events": [{"id": EVENT, "competitions": [deepcopy(comp)]}]}
        pregame = deepcopy(scoreboard)
        pregame["events"][0]["competitions"][0]["status"]["type"] = {"completed": False, "state": "pre"}
        for row, points in zip(scoreboard["events"][0]["competitions"][0]["competitors"], (30, 26)):
            row["linescores"] = [{"value": points} for _ in range(4)]

        with TemporaryDirectory() as directory, patch.object(sources, "CACHE", Path(directory)), \
             patch.object(sources, "http_json", side_effect=[pregame, summary, scoreboard]) as fetch, \
             patch("bestbets_schedule_details.fetch_game_history", return_value={}):
            daily, _ = sources.espn_day_scoreboard("20261120", ttl_seconds=120)
            self.assertEqual(daily, pregame)
            result = load_game_details(EVENT, "NYK", "BOS", "final")
            self.assertEqual(len(result["quarters"]), 4)
            self.assertEqual(fetch.call_count, 3)
            daily, _ = sources.espn_day_scoreboard("20261120", ttl_seconds=120)
            self.assertEqual(daily, scoreboard)
            self.assertEqual(fetch.call_count, 3)

    def test_scoreboard_fallback_requires_same_event_and_both_teams(self):
        raw={"events":[
            {"id":EVENT, "competitions":[{"id":EVENT,"competitors":[
                {"homeAway":"away","team":{"abbreviation":"NY"},
                 "linescores":[{"value":26},{"value":28}]},
                {"homeAway":"home","team":{"abbreviation":"BOS"},
                 "linescores":[{"value":29},{"value":33}]}
            ]}]}
        ]}
        with patch("sources.memoized_json",return_value=(raw,{"stale":False})) as fetch:
            result=_verified_scoreboard_quarters(EVENT,"NYK","BOS","2026-11-21T01:00:00Z")
        self.assertEqual(result[1],{"period":"Q2","away":28,"home":33})
        self.assertEqual(fetch.call_args.kwargs["params"]["dates"],"20261120")
        raw["events"][0]["competitions"][0]["competitors"][0]["team"]["abbreviation"]="ATL"
        with patch("sources.memoized_json",return_value=(raw,{"stale":False})):
            self.assertEqual(_verified_scoreboard_quarters(EVENT,"NYK","BOS","2026-11-21T01:00:00Z"),[])

    def test_history_has_only_completed_prior_verified_games_across_seasons(self):
        def fixture(event_id, when, away="CHA", home="ATL", state="post"):
            return {
                "id":str(event_id),"date":when,
                "status":{"type":{"completed":state=="post","state":state}},
                "competitions":[{"id":str(event_id),"date":when,"competitors":[
                    {"homeAway":"away","team":{"abbreviation":away},"score":"97"},
                    {"homeAway":"home","team":{"abbreviation":home},"score":"111"},
                ]}]
            }
        old=fixture("4018100000","2026-03-05T01:00:00Z")
        current=fixture("4018100001","2026-11-01T01:00:00Z")
        future=fixture("4018100002","2026-12-01T01:00:00Z")
        pending=fixture("4018100003","2026-11-10T01:00:00Z",state="pre")
        wrong=fixture("4018100004","2026-11-03T01:00:00Z",away="MIA",home="ATL")
        self.assertIsNone(_verified_schedule_event(pending))
        self.assertIsNone(_verified_schedule_event({"id":"fake"}))
        def response(key,url,params=None,**kwargs):
            season=params["season"]
            if season==2026:
                return ({"events":[old]},{"stale":False})
            if "/teams/30/" in url:
                return ({"events":[current,future,pending,wrong]},{"stale":False})
            return ({"events":[current]},{"stale":False})
        with patch("sources.memoized_json",side_effect=response) as fetch:
            result=fetch_game_history("CHA","ATL","2026-11-21T01:00:00Z","4018100999")
        self.assertEqual([g["id"] for g in result["h2h"]],["4018100001","4018100000"])
        self.assertEqual(result["recent"]["CHA"][0]["id"],"4018100001")
        self.assertTrue(result["coverage"])
        self.assertFalse(result["error"])
        self.assertEqual(fetch.call_count,3)

    def test_no_invented_history_if_espn_is_unavailable(self):
        with patch("sources.memoized_json",side_effect=TimeoutError("ESPN")):
            result=fetch_game_history("CHA","ATL","2026-11-21T01:00:00Z",EVENT)
        self.assertEqual(result["h2h"],[])
        self.assertEqual(result["recent"]["CHA"],[])
        self.assertTrue(result["error"])

    def test_game_details_integrates_history_and_scoreboard_fallback(self):
        raw=sample()
        for c in raw["header"]["competitions"][0]["competitors"]:
            c.pop("linescores")
        scoreboard={"events":[{"id":EVENT,"competitions":[{
            "id":EVENT,"competitors":[
                {"homeAway":"away","team":{"abbreviation":"NY"},"linescores":[{"value":26}]},
                {"homeAway":"home","team":{"abbreviation":"BOS"},"linescores":[{"value":29}]}
            ]}]}]}
        def response(key,url,params=None,**kwargs):
            if "scoreboard" in url:return (scoreboard,{"stale":False})
            return (raw,{"stale":False})
        history={"h2h":[],"recent":{"NYK":[],"BOS":[]},"coverage":[{"team":"NYK","season":2027}],"error":""}
        with patch("sources.memoized_json",side_effect=response), \
             patch("bestbets_schedule_details.fetch_game_history",return_value=history):
            result=load_game_details(EVENT,"NYK","BOS","final")
        self.assertEqual(result["quarters"],[{"period":"Q1","away":26,"home":29}])
        self.assertEqual(result["history"],history)

    def test_future_fixture_loads_history_without_boxscore(self):
        history={"h2h":[{"id":"4018100000","start":"2026-02-11T01:00:00Z",
                         "away":"NYK","home":"BOS","away_score":108,
                         "home_score":99,"state":"final"}],
                 "recent":{"NYK":[],"BOS":[]},"coverage":[],"error":""}
        with patch("bestbets_schedule_details.fetch_game_history",return_value=history) as get_history, \
             patch("sources.memoized_json",side_effect=AssertionError("no pregame boxscore")):
            details=load_scheduled_game_history(EVENT,"NYK","BOS","2026-11-25T00:30:00Z")
        self.assertTrue(details["pregame"])
        self.assertEqual(details["quarters"],[])
        self.assertEqual(details["team_stats"],[])
        self.assertEqual(details["leaders"],{"away":[],"home":[]})
        self.assertEqual(details["history"],history)
        get_history.assert_called_once_with("NYK","BOS","2026-11-25T00:30:00Z",EVENT)

    def test_scheduled_history_validates_team_event_and_start(self):
        for event_id in ("evil","../../event","1234x789012"):
            with self.assertRaises(ValueError):
                load_scheduled_game_history(event_id,"NYK","BOS","2026-11-25T00:30:00Z")
        with self.assertRaises(ValueError):
            load_scheduled_game_history(EVENT,"NYK","NYK","2026-11-25T00:30:00Z")
        with self.assertRaises(ValueError):
            load_scheduled_game_history(EVENT,"NYK","BOS","2026-11-25")
        with patch("bestbets_schedule_details.fetch_game_history",side_effect=TimeoutError()):
            data=load_scheduled_game_history(EVENT,"NYK","BOS","2026-11-25T00:30:00Z")
        self.assertEqual(data["history"]["h2h"],[])
        self.assertTrue(data["history"]["error"])


if __name__ == "__main__":
    unittest.main()
