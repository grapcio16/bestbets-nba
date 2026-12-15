"""Offline tests: no network or production database."""
import unittest
from unittest.mock import patch, MagicMock

import pandas as pd

from tracker_player_retry import (
    final_player_evidence, pick_due_games, next_retry, settle_players_bounded,
)

NOW = pd.Timestamp("2026-12-15T17:00:00Z")
GAME = {"game_id":"401001234","home":"BOS","away":"NYK",
        "home_score":110,"away_score":100,"status_code":3,
        "start_utc":NOW-pd.Timedelta(hours=8)}


def payload():
    return {"header":{"id":GAME["game_id"],"competitions":[{
        "id":GAME["game_id"],"status":{"type":{"completed":True,"state":"post"}},
        "competitors":[
            {"homeAway":"home","team":{"abbreviation":"BOS"},"score":"110"},
            {"homeAway":"away","team":{"abbreviation":"NY"},"score":"100"}
        ]}]},
        "boxscore":{"players":[{"team":{"abbreviation":"BOS"},"statistics":[{
            "labels":["MIN","PTS","REB","AST"],
            "athletes":[
                {"athlete":{"id":"123","displayName":"Test DNP"},"didNotPlay":True},
                {"athlete":{"id":"456","displayName":"Test Played"},
                 "didNotPlay":False,"stats":["30","20","5","4"]},
                {"athlete":{"id":"789","displayName":"Test Missing"}}
            ]}]}]}}


class RetryTests(unittest.TestCase):
    def test_explicit_dnp_only(self):
        rows,dnp=final_player_evidence(payload(),GAME)
        self.assertEqual(dnp,{("123","BOS")})
        self.assertEqual([r["PLAYER_ID"] for r in rows],["456"])

    def test_conflicting_played_evidence_blocks_dnp(self):
        p=payload()
        p["boxscore"]["players"][0]["statistics"][0]["athletes"].append(
            {"athlete":{"id":"123","displayName":"Conflicting"},
             "didNotPlay":False,"stats":["12","2","1","1"]})
        _,dnp=final_player_evidence(p,GAME)
        self.assertNotIn(("123","BOS"),dnp)

    def test_dnp_row_with_positive_minutes_is_not_confirmed(self):
        p=payload()
        p["boxscore"]["players"][0]["statistics"][0]["athletes"][0]["stats"]=[
            "11","2","1","1"]
        _,dnp=final_player_evidence(p,GAME)
        self.assertNotIn(("123","BOS"),dnp)

    def test_wrong_event_score_or_live_rejected(self):
        for kind in ("event","score","live"):
            p=payload()
            if kind=="event":
                p["header"]["id"]="999"
            elif kind=="score":
                p["header"]["competitions"][0]["competitors"][0]["score"]="111"
            else:
                p["header"]["competitions"][0]["status"]["type"]={"state":"in"}
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                final_player_evidence(p,GAME)

    def test_bounded_fair_queue_excludes_review_and_future(self):
        games=[{"game_id":str(i),"start_utc":NOW-pd.Timedelta(days=i),
                "state":None,"next_retry_at":None,"last_checked_at":None}
               for i in range(1,21)]
        games[0]["state"]="REVIEW_REQUIRED"
        games[1]["next_retry_at"]=NOW+pd.Timedelta(hours=1)
        chosen=pick_due_games(games,NOW,6)
        ids=[g["game_id"] for g in chosen]
        self.assertEqual(ids,["3","4","5","6","20","19"])
        self.assertEqual(len(set(ids)),6)

    def test_retry_backoff_and_terminal_review(self):
        self.assertEqual(next_retry(1,NOW,True,False),
                         ("RETRY_REQUIRED",NOW+pd.Timedelta(hours=2)))
        self.assertEqual(next_retry(4,NOW,True,True),
                         ("DATA_UNAVAILABLE",NOW+pd.Timedelta(hours=72)))
        self.assertEqual(next_retry(5,NOW,True,True),("REVIEW_REQUIRED",None))
        self.assertEqual(next_retry(5,NOW,False,True),("RESOLVED",None))

    def test_batch_settles_before_classification_and_dnp_stays_null(self):
        conn=MagicMock()
        conn.__enter__.return_value=conn
        entry={"game_id":GAME["game_id"],"start_utc":GAME["start_utc"],
               "state":None,"attempts":0,"last_checked_at":None,"next_retry_at":None,
               "identities":{("123","BOS"),("456","BOS"),("789","BOS")}}
        remaining={**entry,"identities":{("123","BOS"),("789","BOS")}}
        reader=MagicMock(return_value=final_player_evidence(payload(),GAME))
        with patch("tracker_postgres.connect",return_value=conn), \
             patch("tracker_postgres.remote_settle_players",return_value=1) as settle, \
             patch("tracker_player_retry._pending",side_effect=[
                 {GAME["game_id"]:entry},{GAME["game_id"]:remaining}]):
            n=settle_players_bounded("unused",pd.DataFrame([GAME]),
                                     fetch_evidence=reader,now=NOW)
        self.assertEqual(n,1)
        reader.assert_called_once()
        settle.assert_called_once()
        inserts=[c.args for c in conn.execute.call_args_list
                 if "INSERT INTO hoopzaro_player_dnp_evidence" in c.args[0]]
        self.assertEqual(len(inserts),1)
        self.assertEqual(inserts[0][1][:3],(GAME["game_id"],"123","BOS"))
        state=[c.args for c in conn.execute.call_args_list
               if "INSERT INTO hoopzaro_player_settlement_retry" in c.args[0]]
        self.assertEqual(state[0][1][2],"DATA_UNAVAILABLE")
        self.assertEqual(state[0][1][3],NOW)
        self.assertEqual(state[0][1][4],NOW+pd.Timedelta(hours=2))
        self.assertFalse(any("UPDATE bestbets_player_forecasts" in c.args[0]
                             for c in conn.execute.call_args_list))


if __name__=="__main__":
    unittest.main()
