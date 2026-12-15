"""Real PostgreSQL integration against an explicitly enabled disposable local service.

Never reads TRACKER_DATABASE_URL or any deployment credentials. The only DSN is
the fixture service in the manual QA job. All games/players are test fixtures.
"""
import json
import os
import unittest
from uuid import uuid4
from unittest.mock import patch, MagicMock

import pandas as pd

LOCAL_DSN = "postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_tracker_qa"
ENABLED = os.environ.get("HOOPZARO_TRACKER_LOCAL_PG_TEST") == "1"


@unittest.skipUnless(ENABLED, "requires explicitly enabled local PostgreSQL fixture")
class LocalTrackerPostgresTests(unittest.TestCase):
    def setUp(self):
        from tracker_postgres import connect, init_remote
        self.connect = connect
        self.url = LOCAL_DSN
        self.now = pd.Timestamp.now(tz="UTC").floor("us")
        self.gid = str(uuid4().int % 10**18 + 10**18)
        self.game = {"game_id":self.gid,"start_utc":self.now-pd.Timedelta(hours=8),
                     "home":"BOS","away":"NYK","home_score":110,"away_score":100,
                     "status_code":3}
        with connect(self.url) as conn:
            init_remote(conn)

    def test_player_settlement_dnp_retry_and_nan_minutes(self):
        from tracker_postgres import remote_store_players
        from tracker_player_retry import settle_players_bounded
        from player_simulation_tracker import MODEL_ID
        start = self.game["start_utc"]
        def forecast(pid):
            return {"game_id":self.gid,"start_utc":start,"player_id":pid,
                    "model_id":MODEL_ID,"team":"BOS","player_name":"Fixture "+pid,
                    "sample_games":7,"pts_pred":12,"reb_pred":4,"ast_pred":3,
                    "fg3m_pred":1,"minutes_pred":24,"source":"fixture"}
        forecasts=[forecast(pid) for pid in ("123","456","789")]
        saved=remote_store_players(self.url,"2026-27",forecasts,
                                    captured_at=start-pd.Timedelta(hours=2))
        self.assertEqual(saved["saved"],3)
        self.assertEqual(remote_store_players(
            self.url,"2026-27",forecasts,captured_at=start-pd.Timedelta(hours=1))["saved"],0)
        played={"GAME_ID":self.gid,"PLAYER_ID":"456","TEAM_ABBREVIATION":"BOS",
                "PTS":21,"REB":5,"AST":4,"FG3M":2,"MIN":31}
        invalid=dict(played,PLAYER_ID="789",MIN=float("nan"))
        reader=MagicMock(return_value=([played,invalid],{("123","BOS")}))
        finals=pd.DataFrame([self.game])
        self.assertEqual(settle_players_bounded(
            self.url,finals,fetch_evidence=reader,now=self.now),1)
        with self.connect(self.url) as conn:
            rows=conn.execute("""SELECT player_id,pts_pred,pts_actual,minutes_actual
                FROM bestbets_player_forecasts WHERE game_id=%s ORDER BY player_id""",
                (self.gid,)).fetchall()
            self.assertEqual(rows,[("123",12.,None,None),("456",12.,21.,31.),
                                   ("789",12.,None,None)])
            dnp=conn.execute("""SELECT player_id,team FROM hoopzaro_player_dnp_evidence_v1
                WHERE game_id=%s""",(self.gid,)).fetchall()
            self.assertEqual(dnp,[("123","BOS")])
            state=conn.execute("""SELECT attempts,state,next_retry_at
                FROM hoopzaro_player_settlement_retry_v1 WHERE game_id=%s""",
                (self.gid,)).fetchone()
            self.assertEqual(state,(1,"DATA_UNAVAILABLE",self.now+pd.Timedelta(hours=2)))
        self.assertEqual(settle_players_bounded(
            self.url,finals,fetch_evidence=reader,
            now=self.now+pd.Timedelta(minutes=30)),0)
        reader.assert_called_once()

    def test_cache_survives_worker_restart(self):
        from tracker_final_cache import FinalBoxscoreCache
        rows=[{"GAME_ID":self.gid,"GAME_DATE":str(self.game["start_utc"]),
               "PLAYER_NAME":f"Fixture {i}","PLAYER_ID":str(i),
               "TEAM_ABBREVIATION":team,"MIN":48,"PTS":pts,"REB":4,"AST":2}
              for team,offset,pts in (("BOS",0,22),("NYK",5,20))
              for i in range(offset+1,offset+6)]
        reader=MagicMock(return_value=(rows,set()))
        cache=FinalBoxscoreCache(self.url,fetch=reader,clock=lambda:self.now)
        first=cache.read_rows(self.game)
        self.assertEqual(len(first),10)
        self.assertEqual(cache.summary()["stored"],1)
        another=FinalBoxscoreCache(self.url,fetch=reader,clock=lambda:self.now)
        self.assertEqual(another.read_rows(self.game),first)
        self.assertEqual(another.summary()["db_hits"],1)
        reader.assert_called_once()

    def test_battle_atomic_issue_duplicate_and_database_deadline(self):
        from tracker_model_battle import run_battle, clean_forecast, MODELS
        from v8_shadow.storage import initialize
        initialize(self.url)
        predictions={m:clean_forecast(110,100,60,40) for m in MODELS}
        future=dict(self.game,start_utc=self.now+pd.Timedelta(hours=5),status_code=1)
        schedule=pd.DataFrame([future])
        finals=pd.DataFrame([self.game])
        with patch("tracker_model_battle.build_forecasts",return_value=(predictions,{})):
            report=run_battle(self.url,schedule,finals,"2026-27",
                              clock=lambda:self.now)
            self.assertEqual(report["saved"],1)
            self.assertEqual(report["complete"],1)
            self.assertEqual(run_battle(self.url,schedule,finals,"2026-27",
                                      clock=lambda:self.now)["saved"],0)
        with self.connect(self.url) as conn:
            saved=conn.execute("""SELECT horizon,forecasts,missing,evidence_cutoff,issued_at
                FROM hoopzaro_model_battle_v1 WHERE game_id=%s""",(self.gid,)).fetchone()
        self.assertEqual(saved[:3],("T6",predictions,{}))
        self.assertLessEqual(saved[3],saved[4])
        # Synthetic process clock is pregame, but the real database clock is
        # past tipoff. SQL must reject the late snapshot, even if Python accepts it.
        old=self.now-pd.Timedelta(hours=8)
        late=dict(future,game_id=str(uuid4().int % 10**18 + 10**18),
                  start_utc=old+pd.Timedelta(hours=5))
        with patch("tracker_model_battle.build_forecasts",return_value=(predictions,{})):
            report=run_battle(self.url,pd.DataFrame([late]),finals,"2026-27",
                              clock=lambda:old)
        self.assertEqual(report["saved"],0)
        self.assertEqual(report["not_inserted"],1)

    def test_battle_settlement_is_append_only(self):
        from tracker_model_battle import DDL, PROTOCOL, MODELS, clean_forecast, settle_battle
        start=self.game["start_utc"]
        predicted={m:clean_forecast(109,101,60,40) for m in MODELS}
        with self.connect(self.url) as conn:
            conn.execute(DDL)
            conn.execute("""INSERT INTO hoopzaro_model_battle_v1
                (protocol,game_id,horizon,season,start_utc,evidence_cutoff,issued_at,
                 home,away,provenance,forecasts,missing)
                VALUES (%s,%s,'T6','2026-27',%s,%s,%s,'BOS','NYK',
                        '{}'::jsonb,%s::jsonb,'{}'::jsonb)""",
                (PROTOCOL,self.gid,start,start-pd.Timedelta(hours=5),
                 start-pd.Timedelta(hours=5),json.dumps(predicted)))
            conn.commit()
        self.assertEqual(settle_battle(self.url,pd.DataFrame([
            dict(self.game,home="CHI")]),self.now),0)
        self.assertEqual(settle_battle(self.url,pd.DataFrame([self.game]),self.now),1)
        self.assertEqual(settle_battle(self.url,pd.DataFrame([
            dict(self.game,home_score=111)]),self.now),0)
        with self.connect(self.url) as conn:
            row=conn.execute("""SELECT forecasts,actual_home,actual_away
                FROM hoopzaro_model_battle_v1 WHERE game_id=%s""",(self.gid,)).fetchone()
        self.assertEqual(row,(predicted,110,100))


if __name__=="__main__":
    unittest.main()
