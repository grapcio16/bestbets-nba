"""Fixture-only real PostgreSQL gate for the emergency tracker stabilization."""
import os
import unittest
from uuid import uuid4

import pandas as pd

LOCAL_DSN = "postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_tracker_qa"


@unittest.skipUnless(os.environ.get("HOOPZARO_TRACKER_LOCAL_PG_TEST")=="1",
                     "requires explicitly enabled local PostgreSQL fixture")
class StabilizationPgTests(unittest.TestCase):
    def test_append_only_player_settlement(self):
        from tracker_postgres import connect, remote_store_players, remote_settle_players
        from player_simulation_tracker import MODEL_ID
        now=pd.Timestamp.now(tz="UTC").floor("us") + pd.Timedelta(hours=10)  # settlement clock
        gid=str(uuid4().int % 10**18 + 10**18)
        start=now-pd.Timedelta(hours=8)
        game={"game_id":gid,"start_utc":start,"home":"BOS","away":"NYK",
              "home_score":110,"away_score":100,"status_code":3}
        forecasts=[{"game_id":gid,"start_utc":start,"player_id":pid,
                    "model_id":MODEL_ID,"team":"BOS","player_name":"Fixture "+pid,
                    "sample_games":7,"pts_pred":12,"reb_pred":4,"ast_pred":3,
                    "fg3m_pred":1,"minutes_pred":24,"source":"fixture"}
                   for pid in ("123","456","789")]
        self.assertEqual(remote_store_players(
            LOCAL_DSN,"2026-27",forecasts,captured_at=start-pd.Timedelta(hours=2))["saved"],3)
        self.assertEqual(remote_store_players(
            LOCAL_DSN,"2026-27",forecasts,captured_at=now)["saved"],0)
        played={"GAME_ID":gid,"PLAYER_ID":"456","TEAM_ABBREVIATION":"BOS",
                "PTS":21,"REB":5,"AST":4,"FG3M":2,"MIN":31}
        invalid=dict(played,PLAYER_ID="789",MIN=float("nan"))
        dnp=dict(played,PLAYER_ID="123",MIN=0,PTS=0,REB=0,AST=0)
        finals=pd.DataFrame([game])
        self.assertEqual(remote_settle_players(LOCAL_DSN,finals,
            fetch_boxscore=lambda g:[played,invalid,dnp],settled_at=now),1)
        self.assertEqual(remote_settle_players(LOCAL_DSN,finals,
            fetch_boxscore=lambda g:[dict(played,PTS=99),invalid,dnp],settled_at=now),0)
        with connect(LOCAL_DSN) as conn:
            rows=conn.execute("""SELECT player_id,pts_pred,pts_actual,minutes_actual
                FROM bestbets_player_forecasts WHERE game_id=%s ORDER BY player_id""",
                (gid,)).fetchall()
        self.assertEqual(rows,[("123",12.,None,None),("456",12.,21.,31.),
                               ("789",12.,None,None)])


if __name__=="__main__":
    unittest.main()
