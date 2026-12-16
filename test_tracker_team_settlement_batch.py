"""Offline and disposable PG tests for batched verified game settlement."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import pandas as pd

from tracker_postgres import TEAM_SETTLEMENT_BATCH_SIZE, remote_settle

NOW=pd.Timestamp("2026-12-16T12:00:00Z")
LOCAL_DSN="postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_tracker_qa"


def final(gid,away=100,home=110,code=3):
    return {"game_id":str(gid),"away_score":away,"home_score":home,"status_code":code}


class FixtureConnection:
    def __init__(self,pending):
        self.pending=pending
        self.calls=[]
        self.rowcount=0

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        return False

    def execute(self,sql,params):
        self.calls.append((sql,params))
        if "UPDATE " in sql:
            self.rowcount=len(params[1])
        return self

    def fetchall(self):
        return self.pending

    def commit(self):
        pass


class TeamBatchTests(unittest.TestCase):
    def run_with(self,history,pending):
        conn=FixtureConnection(pending)
        with patch("tracker_postgres.connect",return_value=conn),patch("tracker_postgres.init_remote"):
            count=remote_settle("fixture",pd.DataFrame(history),settled_at=NOW)
        return conn,count

    def test_only_two_pending_keys_in_448_finals(self):
        history=[final(1000+i) for i in range(448)]
        conn,n=self.run_with(history,[("1001",),("1001",),("1010",),("9999",)])
        self.assertEqual(n,2)
        self.assertEqual(len(conn.calls),2)
        _,keys,away,home,_=conn.calls[1][1]
        self.assertEqual(list(zip(keys,away,home)),[("1001",100,110),("1010",100,110)])
        sql=conn.calls[1][0]
        self.assertNotIn("1001",sql)
        for guard in ("f.away_score IS NULL","f.home_score IS NULL",
                      "f.settled_at_utc IS NULL","f.forecast_time_utc < f.start_utc",
                      "f.start_utc <= %s"):
            self.assertIn(guard,sql)

    def test_no_pending_update(self):
        conn,n=self.run_with([final(1000)],[("1001",)])
        self.assertEqual(n,0)
        self.assertEqual(len(conn.calls),1)

    def test_conflicting_duplicates_invalid_and_nonfinal_scores_rejected(self):
        history=[final(1),final(1,away=102),final(2,away=100.5),
                 final(3,home=100),final(4,away=float("inf")),final(5,code=2),
                 final(6,away=54),final(7,home=201),final(8,code=3.1),
                 final(9),final(9)]
        conn,n=self.run_with(history,[(str(i),) for i in range(1,10)])
        self.assertEqual(n,1)
        self.assertEqual(conn.calls[-1][1][1],["9"])

    def test_invalid_finals_never_open_connection(self):
        with patch("tracker_postgres.connect") as conn:
            self.assertEqual(remote_settle("fixture",pd.DataFrame([final("invalid")]),NOW),0)
            conn.assert_not_called()

    def test_bounded_batches(self):
        n=TEAM_SETTLEMENT_BATCH_SIZE*2+3
        conn,count=self.run_with([final(i) for i in range(1000,1000+n)],
                                 [(str(i),) for i in range(1000,1000+n)])
        self.assertEqual(count,n)
        self.assertEqual([len(call[1][1]) for call in conn.calls[1:]],
                         [TEAM_SETTLEMENT_BATCH_SIZE,TEAM_SETTLEMENT_BATCH_SIZE,3])


@unittest.skipUnless(os.environ.get("HOOPZARO_TRACKER_LOCAL_PG_TEST")=="1",
                     "requires explicitly enabled local PostgreSQL fixture")
class TeamBatchPgTests(unittest.TestCase):
    def test_multi_model_idempotence_and_immutable_guards(self):
        from tracker_postgres import connect,init_remote
        gids=[str(uuid4().int % 10**18 + 10**18) for _ in range(4)]
        season="2092-93"
        start=NOW-pd.Timedelta(hours=8)
        prior_stamp=(start+pd.Timedelta(hours=3)).to_pydatetime()
        rows=[
          (gids[0],"test_a",start,start-pd.Timedelta(hours=1),None,None,None),
          (gids[0],"test_b",start,start-pd.Timedelta(hours=1),None,None,None),
          (gids[0],"existing",start,start-pd.Timedelta(hours=1),95,103,prior_stamp),
          (gids[0],"late",start,start+pd.Timedelta(minutes=1),None,None,None),
          (gids[0],"partial",start,start-pd.Timedelta(hours=1),100,None,None),
          (gids[0],"timestamp_only",start,start-pd.Timedelta(hours=1),None,None,prior_stamp),
          (gids[1],"future",NOW+pd.Timedelta(hours=1),NOW,None,None,None),
          (gids[2],"conflict",start,start-pd.Timedelta(hours=1),None,None,None),
          (gids[3],"unmatched",start,start-pd.Timedelta(hours=1),None,None,None),
        ]
        with connect(LOCAL_DSN) as conn:
            init_remote(conn)
            for gid,model,tip,captured,away,home,settled in rows:
                conn.execute("""INSERT INTO bestbets_forecasts_by_model
                    (game_id,model_id,season,forecast_time_utc,start_utc,away,home,
                    away_points,home_points,away_win_pct,home_win_pct,total_points,
                    source,warning,away_score,home_score,settled_at_utc)
                    VALUES(%s,%s,%s,%s,%s,'NYK','BOS',105,115,40,60,220,
                           'fixture','',%s,%s,%s)""",
                    (gid,model,season,captured.to_pydatetime(),tip.to_pydatetime(),away,home,settled))
            conn.commit()
        try:
            finals=pd.DataFrame([final(gids[0]),final(gids[1]),final(gids[2]),
                                 final(gids[2],away=105)])
            self.assertEqual(remote_settle(LOCAL_DSN,finals,NOW),2)
            self.assertEqual(remote_settle(LOCAL_DSN,finals,NOW),0)
            revised=pd.DataFrame([final(gids[0],away=111,home=120)])
            self.assertEqual(remote_settle(LOCAL_DSN,revised,NOW),0)
            with connect(LOCAL_DSN) as conn:
                result=conn.execute("""SELECT model_id,away_score,home_score,settled_at_utc
                    FROM bestbets_forecasts_by_model WHERE season=%s""",(season,)).fetchall()
            by={m:(a,h,t) for m,a,h,t in result}
            for m in ("test_a","test_b"):
                self.assertEqual(by[m],(100,110,NOW.to_pydatetime()))
            self.assertEqual(by["existing"],(95,103,prior_stamp))
            self.assertEqual(by["partial"],(100,None,None))
            self.assertEqual(by["timestamp_only"],(None,None,prior_stamp))
            for m in ("late","future","conflict","unmatched"):
                self.assertEqual(by[m],(None,None,None))
        finally:
            with connect(LOCAL_DSN) as conn:
                conn.execute("DELETE FROM bestbets_forecasts_by_model WHERE season=%s",(season,))
                conn.commit()


if __name__=="__main__":
    unittest.main()
