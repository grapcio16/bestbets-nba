"""DNP fixtures: network-free, real PostgreSQL only on explicit local test gate."""
import copy
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import pandas as pd

from tracker_player_dnp import bounds, reconcile, verified_candidates
from tracker_player_backlog_audit import classify_final_player_evidence
from test_tracker_player_backlog_audit import GAME, payload

NOW=pd.Timestamp("2026-12-17T00:00:00Z")
START=pd.Timestamp(GAME["start_utc"]).to_pydatetime()
LOCAL_DSN="postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_tracker_qa"


class CandidateTests(unittest.TestCase):
    def test_explicit_dnp_only_exact_identity_and_start(self):
        rows=[(GAME["game_id"],pid,team,start,n) for pid,team,start,n in (
            ("123","BOS",START,2),("456","BOS",START,1),
            ("789","BOS",START,1),("999","BOS",START,1),
            ("123","NYK",START,1),("123","BOS",START+pd.Timedelta(hours=1),1))]
        found,summary=verified_candidates(rows,pd.DataFrame([GAME]),
            fetch_evidence=lambda g:classify_final_player_evidence(payload(),g))
        self.assertEqual(len(found),1)
        self.assertEqual(found[0][:3],(GAME["game_id"],"123","BOS"))
        self.assertEqual(found[0][-1],2)
        self.assertEqual(summary["pending_forecast_rows"],7)

    def test_partial_or_mismatched_event_never_accepted(self):
        rows=[(GAME["game_id"],"123","BOS",START,2)]
        for report in ({"game_id":GAME["game_id"],"status":"partial","explicit_dnp":[("123","BOS")]},
                       {"game_id":"999","status":"verified","explicit_dnp":[("123","BOS")]}):
            found,summary=verified_candidates(rows,pd.DataFrame([GAME]),
                fetch_evidence=lambda g:report)
            self.assertEqual(found,[])
            self.assertEqual(summary["unverified_forecast_rows"],2)

    def test_duplicate_game_evidence_rejected(self):
        found,summary=verified_candidates([(GAME["game_id"],"123","BOS",START,2)],
            pd.DataFrame([GAME,GAME]),fetch_evidence=lambda g: self.fail("duplicate fetched"))
        self.assertFalse(found)
        self.assertEqual(summary["unverified_forecast_rows"],2)

    def test_flag_with_nonzero_or_malformed_stats_not_dnp(self):
        for stats in (["0","1","0","0"],["0","0","3","0"],["0","0"],
                      ["NaN","0","0","0"],["0","unknown","0","0"]):
            p=payload()
            p["boxscore"]["players"][0]["statistics"][0]["athletes"][0]["stats"]=stats
            self.assertEqual(classify_final_player_evidence(p,GAME)["explicit_dnp"],[])

    def test_historical_bounds(self):
        for first,end in (("2026-10-01","2026-12-15"),("2026-12-15","2026-12-17"),
                          ("2026-12-16","2026-12-15")):
            with self.assertRaises(ValueError):
                bounds("2026-27",first,end,NOW)

    def test_apply_requires_explicit_count_before_db_access(self):
        with patch("tracker_player_dnp.connect") as conn:
            with self.assertRaises(ValueError):
                reconcile("unused","2026-27","2026-12-15","2026-12-15",
                          pd.DataFrame([GAME]),apply=True,now=NOW)
            conn.assert_not_called()


@unittest.skipUnless(os.environ.get("HOOPZARO_TRACKER_LOCAL_PG_TEST")=="1",
                     "requires explicitly enabled local PostgreSQL fixture")
class DnpPostgresTests(unittest.TestCase):
    def test_real_pg_dry_run_rollback_idempotence_and_played_precedence(self):
        from tracker_postgres import connect, init_remote, _player_status_counts
        from tracker_player_dnp import DNP_TABLE
        # Dedicated isolated season and fixture event; no production URL.
        gid=str(uuid4().int % 10**18 + 10**18)
        season="2091-92"
        game=dict(GAME,game_id=gid)
        p=payload()
        p["header"]["id"]=gid
        p["header"]["competitions"][0]["id"]=gid
        def fetch(g):
            return classify_final_player_evidence(p,g)
        def run(**kwargs):
            return reconcile(LOCAL_DSN,season,"2026-12-15","2026-12-15",
                pd.DataFrame([game]),now=NOW,fetch_evidence=fetch,**kwargs)
        with connect(LOCAL_DSN) as conn:
            init_remote(conn)
            for pid,model,team,actual,late in (
                ("123","test_a","BOS",None,False),
                ("123","test_b","BOS",None,False),
                ("456","test_a","BOS",21,False),
                ("789","test_a","BOS",None,False),
                ("999","test_a","NYK",None,False),
                ("888","test_a","NYK",None,True)):
                conn.execute("""INSERT INTO bestbets_player_forecasts
                  (game_id,model_id,player_id,season,forecast_time_utc,start_utc,team,
                   player_name,pts_pred,reb_pred,ast_pred,fg3m_pred,minutes_pred,sample_games,
                   source,pts_actual)
                  VALUES (%s,%s,%s,%s,%s,%s,%s,'Fixture',12,4,3,1,24,7,'fixture',%s)""",
                  (gid,model,pid,season,START+pd.Timedelta(hours=1) if late else
                   START-pd.Timedelta(hours=1),START,team,actual))
            conn.commit()
        try:
            def snapshot():
                with connect(LOCAL_DSN) as conn:
                    rows=conn.execute("""SELECT * FROM bestbets_player_forecasts
                        WHERE game_id=%s ORDER BY player_id,model_id""",(gid,)).fetchall()
                    exists=conn.execute("SELECT to_regclass(%s)",(DNP_TABLE,)).fetchone()[0]
                    facts=conn.execute("""SELECT game_id,player_id,team FROM
                        bestbets_player_dnp_evidence WHERE game_id=%s""",(gid,)).fetchall() if exists else []
                    return rows,exists,facts
            original,existed,_=snapshot()
            with connect(LOCAL_DSN) as conn:
                before_dnp=_player_status_counts(conn,season,as_of=NOW)
                self.assertEqual(before_dnp["dnp_verified"],0)
                self.assertEqual(before_dnp["unresolved_started"],5)
            dry=run()
            self.assertEqual(dry["new_dnp_identities"],1)
            self.assertEqual(dry["new_dnp_forecast_rows"],2)
            self.assertEqual(snapshot(),(original,existed,[]))
            with self.assertRaises(ValueError):
                run(apply=True,expected_new_identities=2)
            self.assertEqual(snapshot(),(original,existed,[]))
            done=run(apply=True,expected_new_identities=1)
            self.assertEqual(done["inserted_identities"],1)
            rows,_,facts=snapshot()
            self.assertEqual(rows,original)
            self.assertEqual(facts,[(gid,"123","BOS")])
            with connect(LOCAL_DSN) as conn:
                counts=_player_status_counts(conn,season,as_of=NOW)
                self.assertEqual(counts,{"saved":6,"settled":1,"pending":5,"dnp_verified":2,
                                         "unresolved":3,"not_started":0,"unresolved_started":3})
                # Verify future vs started segmentation on the same immutable rows.
                before=_player_status_counts(conn,season,as_of=START-pd.Timedelta(hours=2))
                self.assertEqual(before["not_started"],5)
                self.assertEqual(before["dnp_verified"],0)
                self.assertEqual(before["unresolved_started"],0)
            self.assertEqual(run()["new_dnp_identities"],0)
            self.assertEqual(run(apply=True,expected_new_identities=0)["inserted_identities"],0)
            # Later actual corrections override the stored sidecar for all models.
            with connect(LOCAL_DSN) as conn:
                conn.execute("""UPDATE bestbets_player_forecasts SET pts_actual=5
                    WHERE game_id=%s AND player_id='123' AND model_id='test_a'""",(gid,))
                conn.commit()
            self.assertEqual(run()["verified_dnp_identities"],0)
            with connect(LOCAL_DSN) as conn:
                counts=_player_status_counts(conn,season,as_of=NOW)
                self.assertEqual(counts["dnp_verified"],0)
                self.assertEqual(counts["settled"],2)
                self.assertEqual(counts["unresolved_started"],4)
        finally:
            with connect(LOCAL_DSN) as conn:
                if conn.execute("SELECT to_regclass(%s)",(DNP_TABLE,)).fetchone()[0]:
                    conn.execute("DELETE FROM bestbets_player_dnp_evidence WHERE game_id=%s",(gid,))
                conn.execute("DELETE FROM bestbets_player_forecasts WHERE game_id=%s",(gid,))
                conn.commit()


if __name__=="__main__":
    unittest.main()
