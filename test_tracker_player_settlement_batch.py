"""Bounded player settlement regression; fixture-only optional PostgreSQL."""
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import pandas as pd

from tracker_postgres import PLAYER_SETTLEMENT_BATCH_SIZE, remote_settle_players

NOW=pd.Timestamp("2026-12-16T10:00:00Z")
LOCAL_DSN="postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_tracker_qa"


def final(gid):
    return dict(game_id=str(gid),status_code=3,start_utc=NOW-pd.Timedelta(hours=8),
                away="NYK",home="BOS",away_score=100,home_score=110)


def row(gid,pid,**kw):
    return dict(dict(GAME_ID=str(gid),PLAYER_ID=str(pid),TEAM_ABBREVIATION="BOS",
                     PTS=20,REB=6,AST=4,FG3M=2,MIN=32),**kw)


class FakeConnection:
    def __init__(self,pending):
        self.pending=pending
        self.calls=[]
        self.batches=[]
        self.rowcount=0
    def __enter__(self): return self
    def __exit__(self,*exc): return False
    def execute(self,sql,params):
        self.calls.append((sql,params))
        if "UPDATE " in sql:
            self.batches.append(params)
            self.rowcount=len(params[1])
        return self
    def fetchall(self): return self.pending
    def commit(self): pass


class PlayerBatchTests(unittest.TestCase):
    def run_fixture(self,pending,rows,finals):
        conn=FakeConnection(pending)
        with patch("tracker_postgres.connect",return_value=conn),patch("tracker_postgres.init_remote"):
            n=remote_settle_players("unused",pd.DataFrame(finals),
                                    fetch_boxscore=lambda g: rows[str(g["game_id"])],settled_at=NOW)
        return conn,n

    def test_batch_is_bounded_and_first_valid_duplicate_is_immutable(self):
        games=[final(str(i)) for i in range(1000,1030)]
        pending=[(g["game_id"],str(i),"BOS") for g in games for i in range(1,11)]
        rows={g["game_id"]:[row(g["game_id"],i,FG3M=None if i==1 else 2) for i in range(1,11)]
              for g in games}
        rows["1000"] += [row("1000",1,PTS=99),row("1000",999),
                         row("1001",1,PTS=66),row("1000",2,TEAM_ABBREVIATION="NYK")]
        conn,n=self.run_fixture(pending,rows,games)
        self.assertEqual(n,300)
        self.assertEqual([len(x[1]) for x in conn.batches],[PLAYER_SETTLEMENT_BATCH_SIZE,44])
        self.assertEqual(len(conn.calls),3)
        seen={}
        for args in conn.batches:
            for gid,pid,team,pts,reb,ast,fg3m,mins in zip(*args[1:9]):
                self.assertNotIn((gid,pid,team),seen)
                seen[(gid,pid,team)]=(pts,reb,ast,fg3m,mins)
        self.assertEqual(seen[("1000","1","BOS")],(20,6,4,None,32))
        self.assertTrue(all(v[0]==20 for v in seen.values()))
        sql=conn.calls[-1][0]
        self.assertIn("f.pts_actual IS NULL",sql)
        self.assertIn("f.forecast_time_utc < f.start_utc",sql)
        self.assertIn("f.start_utc <= %s",sql)

    def test_invalid_nonplaying_and_absent_never_update(self):
        pending=[("1000",str(i),"BOS") for i in range(1,6)]
        rows={"1000":[row("1000",1,MIN=0),row("1000",2,PTS=float("nan")),
                       row("1000",3,MIN=float("nan")),row("1000",4,TEAM_ABBREVIATION="NYK")]}
        conn,n=self.run_fixture(pending,rows,[final("1000")])
        self.assertEqual(n,0)
        self.assertEqual(len(conn.calls),1)


@unittest.skipUnless(os.environ.get("HOOPZARO_TRACKER_LOCAL_PG_TEST")=="1",
                     "requires explicitly enabled local PostgreSQL fixture")
class PlayerBatchPostgresTests(unittest.TestCase):
    def test_real_postgres_all_models_exact_keys_and_replay(self):
        from tracker_postgres import connect,init_remote
        gid=str(uuid4().int%10**18+10**18)
        game=final(gid)
        start=game["start_utc"]
        with connect(LOCAL_DSN) as conn:
            init_remote(conn)
            sql="""INSERT INTO bestbets_player_forecasts
              (game_id, model_id, player_id, season, forecast_time_utc,start_utc,team,player_name,
               pts_pred,reb_pred,ast_pred,fg3m_pred,minutes_pred,sample_games,source,pts_actual)
              VALUES (%s,%s,%s,'2026-27',%s,%s,%s,'Fixture',15,3,2,1,25,10,'fixture',%s)"""
            for model,pid,team,captured,actual in [
                ("fixture_a","1","BOS",start-pd.Timedelta(hours=1),None),
                ("fixture_b","1","BOS",start-pd.Timedelta(hours=1),None),
                ("fixture_a","2","NYK",start-pd.Timedelta(hours=1),None),
                ("fixture_a","3","BOS",start,None),
                ("fixture_a","4","BOS",start-pd.Timedelta(hours=1),26),
                ("fixture_a","5","BOS",start-pd.Timedelta(hours=1),None)]:
                conn.execute(sql,(gid,model,pid,captured,start,team,actual))
            conn.commit()
        data=[row(gid,1,FG3M=None),row(gid,1,PTS=99),row(gid,2),
              row(gid,3),row(gid,4),row(gid,5,MIN=0)]
        self.assertEqual(remote_settle_players(LOCAL_DSN,pd.DataFrame([game]),fetch_boxscore=lambda _:data,settled_at=NOW),2)
        self.assertEqual(remote_settle_players(LOCAL_DSN,pd.DataFrame([game]),fetch_boxscore=lambda _:[row(gid,1,PTS=80)],settled_at=NOW),0)
        with connect(LOCAL_DSN) as conn:
            actuals=conn.execute("""SELECT model_id,player_id,pts_actual,fg3m_actual,pts_pred
                 FROM bestbets_player_forecasts WHERE game_id=%s ORDER BY player_id,model_id""",(gid,)).fetchall()
        self.assertEqual(actuals,[("fixture_a","1",20.,None,15.),("fixture_b","1",20.,None,15.),
                                  ("fixture_a","2",None,None,15.),("fixture_a","3",None,None,15.),
                                  ("fixture_a","4",26.,None,15.),("fixture_a","5",None,None,15.)])

if __name__=="__main__":
    unittest.main()
