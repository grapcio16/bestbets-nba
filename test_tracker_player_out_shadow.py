"""Research OUT shadow identity, time, feed quality and integration fixtures."""
from __future__ import annotations
import unittest
import os
from uuid import uuid4
from unittest.mock import patch

import pandas as pd

from tracker_player_out_shadow import confirmed_out_names, OUT_SHADOW_MODEL_ID

NOW=pd.Timestamp("2026-12-16T12:00:00Z")
GAME={"game_id":"401001234","start_utc":NOW+pd.Timedelta(hours=2),
      "home":"BOS","away":"NYK","status_code":1}
META={"source":"live","stale":False,"timestamp":(NOW-pd.Timedelta(minutes=2)).isoformat()}

def logs():
    return pd.DataFrame([
        {"TEAM_ABBREVIATION":team,"PLAYER_NAME":f"Fixture {team} {i}","PLAYER_ID":str(base+i),
         "GAME_ID":f"{team}-{day}","GAME_DATE":NOW-pd.Timedelta(days=day),
         "PTS":12+i,"REB":4,"AST":3,"FG3M":2,"MIN":25+i}
        for team,base in (("BOS",1000),("NYK",2000))
        for i in range(1,8) for day in range(1,6)
    ])

def out(pid="1001",team="BOS",name="Fixture BOS 1",status="Out"):
    return {"athlete_id":pid,"team":team,"player":name,"status":status}

class OutEvidenceTests(unittest.TestCase):
    def test_feed_collision_is_order_independent_and_default_is_unchanged(self):
        from sources import injuries
        def entry(pid, name="Fixture BOS 1", status="Out"):
            return {"athlete": {"id": pid, "displayName": name,
                                "team": {"abbreviation": "BOS"}}, "status": status}
        valid = entry("1001")
        for other in (entry("9999"), entry(None), entry("9999", "Fixture BOS-1"),
                      entry("9999", status="Questionable")):
            for rows in ([valid, other], [other, valid]):
                with patch("sources.memoized_json", return_value=({"injuries": rows}, META)):
                    feed, meta = injuries(refresh=True, preserve_ids=True)
                    self.assertEqual(len(feed), 2)
                    self.assertFalse(confirmed_out_names(logs(), feed, meta, GAME, NOW)[1])
                    if other["status"] == "Out" and other["athlete"]["displayName"] == "Fixture BOS 1":
                        self.assertEqual(len(injuries()[0]), 1)

    def test_identical_repeated_out_still_matches(self):
        from sources import injury_rows
        row = {"athlete": {"id": "1001", "displayName": "Fixture BOS 1"},
               "teamAbbreviation": "BOS", "status": "Out"}
        feed = injury_rows([row, row], preserve_ids=True)
        self.assertEqual(len(feed), 1)
        self.assertEqual(confirmed_out_names(logs(), feed, META, GAME, NOW)[1], {"1001"})

    def test_exact_unambiguous_identity_only(self):
        rows=[out(),out("1002","BOS","Fixture BOS 2","Questionable"),
              out("1003","NYK","Fixture BOS 3"),out("2002","NYK","Incorrect name"),
              out("2003","NYK","Fixture NYK 3"),out("2003","NYK","Fixture NYK 3","Day-to-Day"),
              out("9999","BOS","Absent")]
        by_team,ids,snap=confirmed_out_names(logs(),pd.DataFrame(rows),META,GAME,NOW)
        self.assertEqual(ids,{"1001"})
        self.assertEqual(by_team["BOS"].to_dict("records"),[{"player":"Fixture BOS 1","status":"Out"}])
        self.assertEqual(snap,pd.Timestamp(META["timestamp"]))

    def test_stale_future_or_postgame_reports_fail_closed(self):
        for meta,observed in [
          ({**META,"stale":True},NOW),
          ({**META,"source":"cache"},NOW),
          ({**META,"timestamp":(NOW-pd.Timedelta(minutes=21)).isoformat()},NOW),
          ({**META,"timestamp":(NOW+pd.Timedelta(minutes=1)).isoformat()},NOW),
          (META,GAME["start_utc"])]:
            self.assertEqual(confirmed_out_names(logs(),pd.DataFrame([out()]),meta,GAME,observed)[1],set())

    def test_name_collisions_and_recent_trade_never_guess(self):
        l=logs()
        row=l.iloc[0].copy()
        row["PLAYER_ID"]="9999"
        l=pd.concat([l,pd.DataFrame([row])],ignore_index=True)
        self.assertEqual(confirmed_out_names(l,pd.DataFrame([out()]),META,GAME,NOW)[1],set())
        l=logs()
        row=l.iloc[0].copy()
        row["TEAM_ABBREVIATION"]="NYK"
        row["GAME_DATE"]=NOW-pd.Timedelta(hours=3)
        l=pd.concat([l,pd.DataFrame([row])],ignore_index=True)
        self.assertEqual(confirmed_out_names(l,pd.DataFrame([out()]),META,GAME,NOW)[1],set())

    def test_never_infer_out_from_absence(self):
        self.assertEqual(confirmed_out_names(logs(),pd.DataFrame(),META,GAME,NOW)[1],set())

class OutShadowIntegrationTests(unittest.TestCase):
    def test_real_simulator_preserves_baselines_and_excludes_only_verified_out(self):
        from player_simulation_tracker import build_player_forecasts,MODEL_ID
        from simulation_shadow_v76 import SHADOW_PLAYER_MODEL_ID
        history=pd.DataFrame([{"game_id":str(401000200+i),"status_code":3,
            "start_utc":NOW-pd.Timedelta(days=i),"home":"BOS","away":"NYK",
            "home_score":105+i,"away_score":103+i} for i in range(1,8)])
        common=dict(fetch_logs=lambda *_a,**_k:(logs(),{}),shadow_v76=True)
        baseline,_=build_player_forecasts(pd.DataFrame([GAME]),history,NOW,**common)
        result,coverage=build_player_forecasts(pd.DataFrame([GAME]),history,NOW,**common,
            shadow_out=True,fetch_injuries=lambda:(pd.DataFrame([out()]),META),
            injury_clock=lambda:NOW)
        self.assertEqual([x for x in result if x["model_id"]!=OUT_SHADOW_MODEL_ID],baseline)
        self.assertIn("1001",{x["player_id"] for x in baseline if x["model_id"]==MODEL_ID})
        self.assertIn(SHADOW_PLAYER_MODEL_ID,{x["model_id"] for x in result})
        shadow=[x for x in result if x["model_id"]==OUT_SHADOW_MODEL_ID]
        self.assertTrue(shadow)
        self.assertNotIn("1001",{x["player_id"] for x in shadow})
        self.assertEqual({x["team"] for x in shadow},{"BOS","NYK"})
        self.assertEqual(coverage["out_shadow_games"],1)
        self.assertTrue(all("V7.7 OUT shadow" in x["source"] for x in shadow))

@unittest.skipUnless(os.environ.get("HOOPZARO_TRACKER_LOCAL_PG_TEST")=="1",
                     "requires explicitly enabled local PostgreSQL fixture")
class OutShadowPostgresTests(unittest.TestCase):
    def test_only_same_cycle_control_and_immutable_replay(self):
        from tracker_postgres import remote_store_players, connect
        from player_simulation_tracker import MODEL_ID
        dsn="postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_tracker_qa"
        gid=str(uuid4().int%10**18+10**18)
        old_gid=str(int(gid)+1)
        capture=pd.Timestamp.now(tz="UTC").floor("us")
        def row(game_id,model,pts=20):
            return dict(game_id=game_id, model_id=model,player_id="1001",team="BOS",
                player_name="Fixture",start_utc=capture+pd.Timedelta(hours=2),sample_games=5,source="fixture",
                pts_pred=pts,reb_pred=5,ast_pred=3,fg3m_pred=2,minutes_pred=30)
        self.assertEqual(remote_store_players(dsn,"2026-27",[row(old_gid,MODEL_ID)],
            captured_at=capture-pd.Timedelta(hours=1))["saved"],1)
        rows=[row(gid,MODEL_ID),row(gid,OUT_SHADOW_MODEL_ID),row(old_gid,OUT_SHADOW_MODEL_ID)]
        self.assertEqual(remote_store_players(dsn,"2026-27",rows,captured_at=capture)["saved"],2)
        replay=[row(gid,MODEL_ID,60),row(gid,OUT_SHADOW_MODEL_ID,60)]
        self.assertEqual(remote_store_players(dsn,"2026-27",replay,
            captured_at=capture+pd.Timedelta(minutes=1))["saved"],0)
        with connect(dsn) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM bestbets_player_forecasts WHERE game_id=%s AND model_id=%s",
                (old_gid,OUT_SHADOW_MODEL_ID)).fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM bestbets_player_forecasts WHERE game_id=%s AND pts_pred=20",
                (gid,)).fetchone()[0],2)

if __name__=="__main__":
    unittest.main()
