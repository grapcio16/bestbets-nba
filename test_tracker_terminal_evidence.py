"""Offline and disposable PostgreSQL validation for recent evidence capture."""
import copy
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import pandas as pd

from tracker_terminal_evidence import classify_game,scan_candidates,record_recent_terminal_evidence

NOW=pd.Timestamp("2026-12-16T10:00:00Z")
START=NOW-pd.Timedelta(hours=8)
LOCAL_DSN="postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_tracker_qa"


def fixture(gid="123",*,start=START):
    g={"game_id":gid,"away":"NYK","home":"BOS","away_score":110,"home_score":114,
       "start_utc":start,"status_code":3}
    status={"type":{"completed":True,"state":"post","name":"STATUS_FINAL"},"period":5}
    sides=[]
    for side,team,pts in [("away","NYK",[25,25,25,25,10]),("home","BOS",[25,25,25,25,14])]:
        sides.append({"homeAway":side,"team":{"abbreviation":team},"score":sum(pts),
            "linescores":[{"period":i,"value":n} for i,n in enumerate(pts,1)]})
    header={"id":gid,"competitions":[{"id":gid,"date":start.isoformat(),"status":status,
                                     "competitors":sides}]}
    summary={"header":copy.deepcopy(header),"boxscore":{"players":[
        {"team":{"abbreviation":"NYK"},"statistics":[{"labels":["MIN","PTS","REB","AST","3PT"],
          "athletes":[{"athlete":{"id":"1","displayName":"Fixture DNP"},"didNotPlay":True,"stats":[]},
            {"athlete":{"id":"2","displayName":"Fixture played"},"didNotPlay":False,
             "stats":["21","15","2","3","1-2"]}]}]},
        {"team":{"abbreviation":"BOS"},"statistics":[{"labels":["MIN","PTS","REB","AST","3PT"],
          "athletes":[{"athlete":{"id":"3","displayName":"Fixture home"},"didNotPlay":False,
             "stats":["22","14","3","2","2-4"]}]}]}
    ]}}
    for t in summary["header"]["competitions"][0]["competitors"]:
        t["linescores"]=[{"displayValue":str(x["value"])} for x in t["linescores"]]
    return g,summary,{"events":[header]}


class TerminalEvidenceTests(unittest.TestCase):
    def test_exact_finals_only_and_explicit_dnp(self):
        g,s,b=fixture()
        r=classify_game(g,True,True,fetch_summary=lambda _:s,fetch_scoreboard=lambda _:b)
        self.assertEqual(r["dnp"],{("1","NYK")})
        self.assertEqual(r["overtime"],([25,25,25,25,10],[25,25,25,25,14]))
        for corrupted in ("score","team","date","game","status","period"):
            bad=copy.deepcopy(b)
            c=bad["events"][0]["competitions"][0]
            if corrupted=="score": c["competitors"][0]["score"]=109
            if corrupted=="team": c["competitors"][0]["team"]["abbreviation"]="CLE"
            if corrupted=="date": c["date"]=(START+pd.Timedelta(hours=1)).isoformat()
            if corrupted=="game": bad["events"][0]["id"]="999"
            if corrupted=="status": c["status"]["type"]["completed"]=False
            if corrupted=="period": c["competitors"][0]["linescores"][0]["period"]=2
            r=classify_game(g,True,True,fetch_summary=lambda _:s,fetch_scoreboard=lambda _:bad)
            self.assertEqual(r["dnp"],{("1","NYK")})
            self.assertIsNone(r["overtime"],corrupted)
    def test_absence_partial_and_ambiguous_never_inferred(self):
        g,s,b=fixture()
        s["boxscore"]["players"][0]["statistics"][0]["athletes"][0]["stats"]=["8","1","0","0","0-0"]
        r=classify_game(g,True,False,fetch_summary=lambda _:s)
        self.assertFalse(r["dnp"])
        s["header"]["competitions"][0]["status"]["type"]["completed"]=False
        r=classify_game(g,True,True,fetch_summary=lambda _:s,fetch_scoreboard=lambda _:b)
        self.assertFalse(r["verified"])
        self.assertIsNone(r["overtime"])
    def test_bounded_recent_intersection_and_duplicate_rejection(self):
        fixtures={str(i):fixture(str(i)) for i in range(100,130)}
        old=fixture("999",start=NOW-pd.Timedelta(hours=49))
        fixtures["999"]=old
        games=[x[0] for x in fixtures.values()]
        games.append(games[0].copy())
        players=[(g["game_id"],"1","NYK",g["start_utc"],2) for g in games]
        quarters=[(g["game_id"],g["start_utc"],"NYK","BOS",4) for g in games]
        d,o,report=scan_candidates(pd.DataFrame(games),players,quarters,NOW,
              fetch_summary=lambda g:fixtures[g["game_id"]][1],
              fetch_scoreboard=lambda g:fixtures[g["game_id"]][2])
        self.assertEqual(len(d),24)
        self.assertEqual(len(o),24)
        self.assertEqual(report["events_deferred"],5)
        self.assertFalse({"100","999"}&{r[0] for r in d})
    def test_regulation_and_incomplete_overtime_are_not_classified(self):
        g,s,b=fixture()
        s["header"]["competitions"][0]["competitors"][0]["linescores"][4]["displayValue"]="9"
        r=classify_game(g,True,True,fetch_summary=lambda _:s,fetch_scoreboard=lambda _:b)
        self.assertIsNone(r["overtime"])


@unittest.skipUnless(os.environ.get("HOOPZARO_TRACKER_LOCAL_PG_TEST")=="1",
                     "requires explicitly enabled local PostgreSQL fixture")
class TerminalEvidencePostgresTests(unittest.TestCase):
    def test_repeat_sidecars_and_immutable_forecasts(self):
        from tracker_postgres import connect,init_remote
        from tracker_player_dnp import DNP_DDL
        from pathlib import Path
        gid=str(uuid4().int%10**18+10**18)
        g,s,b=fixture(gid)
        with connect(LOCAL_DSN) as conn:
            init_remote(conn)
            conn.execute(DNP_DDL)
            conn.execute(Path("tests/fixtures/quarter_overtime_schema.sql").read_text())
            conn.execute("""INSERT INTO bestbets_forecasts_by_model
              (game_id,model_id,season,forecast_time_utc,start_utc,away,home,away_points,home_points,
               away_win_pct,home_win_pct,total_points,source,away_score,home_score)
              VALUES (%s,'fixture','2026-27',%s,%s,'NYK','BOS',108,112,45,55,220,'fixture',110,114)""",
              (gid,START-pd.Timedelta(hours=1),START))
            for q in range(1,5):
                conn.execute("""INSERT INTO bestbets_quarter_forecasts
                  (game_id,model_id,quarter,season,forecast_time_utc,start_utc,away,home,
                   away_points,home_points,away_win_pct,home_win_pct,tie_pct,away_sample,home_sample,source)
                  VALUES (%s,'fixture',%s,'2026-27',%s,%s,'NYK','BOS',25,27,45,50,5,10,10,'fixture')""",
                  (gid,q,START-pd.Timedelta(hours=1),START))
            for pid in ("1","9"):
                conn.execute("""INSERT INTO bestbets_player_forecasts
                  (game_id,model_id,player_id,season,forecast_time_utc,start_utc,team,player_name,
                   pts_pred,reb_pred,ast_pred,fg3m_pred,minutes_pred,sample_games,source)
                  VALUES (%s,'fixture',%s,'2026-27',%s,%s,'NYK','Fixture',15,3,2,1,25,10,'fixture')""",
                  (gid,pid,START-pd.Timedelta(hours=1),START))
            conn.commit()
        kwargs=dict(now=NOW,fetch_summary=lambda _:s,fetch_scoreboard=lambda _:b)
        result=record_recent_terminal_evidence(LOCAL_DSN,"2026-27",pd.DataFrame([g]),dry_run=True,**kwargs)
        self.assertEqual((result["dnp_inserted"],result["overtime_inserted"]),(0,0))
        result=record_recent_terminal_evidence(LOCAL_DSN,"2026-27",pd.DataFrame([g]),**kwargs)
        self.assertEqual((result["dnp_inserted"],result["overtime_inserted"]),(1,1))
        replay=record_recent_terminal_evidence(LOCAL_DSN,"2026-27",pd.DataFrame([g]),**kwargs)
        self.assertEqual((replay["dnp_inserted"],replay["overtime_inserted"]),(0,0))
        with connect(LOCAL_DSN) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM bestbets_quarter_forecasts WHERE game_id=%s AND away_actual IS NULL AND home_actual IS NULL",(gid,)).fetchone()[0],4)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM bestbets_player_forecasts WHERE game_id=%s AND pts_actual IS NULL",(gid,)).fetchone()[0],2)
            self.assertEqual(conn.execute("SELECT player_id FROM bestbets_player_dnp_evidence WHERE game_id=%s",(gid,)).fetchall(),[("1",)])


if __name__=="__main__":
    unittest.main()
