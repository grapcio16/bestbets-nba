import unittest
import pandas as pd
from bestbets_centre_watch import watch_targets, latest_verified_appearance

class CentreWatchTest(unittest.TestCase):
    def test_only_bounded_trusted_roster_or_leader_ids(self):
        roster={"players":[{"id":"11","name":"Synthetic One","team":"BOS"},{"id":"12","name":"Synthetic Two","team":"ATL"}]}
        leaders=[{"athlete_id":"13","name":"Synthetic Three","team":"DET"}]
        self.assertEqual([x["id"] for x in watch_targets(["13","fake","11","12"],roster,leaders)],["13","11"])
        self.assertEqual(watch_targets("11",roster,leaders),[])
    def test_espn_leaders_without_roster(self):
        leaders = [{"athlete_id": "3975", "name": "Stephen Curry", "team": "GS"},
                   {"athlete_id": "11", "name": "New York player", "team": "NY"}]
        targets = watch_targets(["3975", "11"], None, leaders)
        self.assertEqual([p["team"] for p in targets], ["GSW", "NYK"])

    def test_only_latest_verified_final_for_same_player(self):
        now=pd.Timestamp("2026-12-09T14:00:00Z")
        games=[{"id":str(401000001+i),"start_utc":f"2026-12-0{i+6}T01:00:00Z","opponent":"ATL","won":True} for i in range(3)]
        team={"season_year":2027,"coverage":"current","stale":False,"teams":{"BOS":games}}
        def row(gid,date,pts=20,player="11"):
            return {"GAME_ID":gid,"GAME_DATE":date,"PLAYER_ID":player,"TEAM_ABBREVIATION":"BOS","OPPONENT":"ATL","MIN":31,"PTS":pts,"REB":7,"AST":5}
        logs=pd.DataFrame([row("401000001","2026-12-06T01:00:00Z"),row("401000002","2026-12-07T01:00:00Z",30),
                           row("401000003","2026-12-08T01:00:00Z",55,player="12"),row("401000099","2026-12-09T02:00:00Z",99)])
        result=latest_verified_appearance(logs,{}, "11",team,now)
        self.assertEqual((result["date"],result["pts"],result["reb"],result["ast"]),("2026-12-07",30,7,5))
        self.assertNotIn("history",result)
        self.assertTrue(latest_verified_appearance(logs,{"stale":True},"11",team,now)["stale"])
        self.assertIsNone(latest_verified_appearance(logs,{},"99",team,now))
        self.assertIsNone(latest_verified_appearance(logs,{},"11",{},now))
    def test_existing_schedule_aliases_are_used_for_recent_form(self):
        from bestbets_team_recent import _event_result
        from datetime import datetime, timezone
        from bestbets_schedule_details import _verified_schedule_event
        for code in ("UTAH","UT","WSA"):
            with self.subTest(code=code):
                event={"id":"401000001","date":"2026-12-06T01:00:00Z",
                    "season":{"type":2,"year":2027},
                    "status":{"type":{"state":"post","completed":True}},
                    "competitions":[{"id":"401000001","competitors":[
                        {"homeAway":"away","team":{"abbreviation":code},"score":"101"},
                        {"homeAway":"home","team":{"abbreviation":"BOS"},"score":"95"}]}]}
                expected="WAS" if code=="WSA" else "UTA"
                verified=_verified_schedule_event(event)
                self.assertEqual(verified["away"],expected)
                result=_event_result(event,"202612",datetime(2026,12,9,tzinfo=timezone.utc),2027)
                self.assertIsNotNone(result)
                self.assertEqual(result[1]["away"],expected)

if __name__=="__main__":
    unittest.main()
