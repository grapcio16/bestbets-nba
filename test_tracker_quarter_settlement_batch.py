"""Fixture-only tests for bounded, append-only PostgreSQL quarter settlement."""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch
from uuid import uuid4

import pandas as pd

from tracker_postgres import (
    QUARTER_SETTLEMENT_BATCH_SIZE, remote_settle_quarters,
)

NOW = pd.Timestamp("2026-12-15T19:00:00Z")
LOCAL_DSN = "postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_tracker_qa"


def final(gid, *, start=None, away_q=(25, 26, 24, 25), home_q=(28, 27, 29, 26)):
    start = NOW-pd.Timedelta(hours=8) if start is None else start
    return dict(game_id=str(gid), start_utc=start, home="BOS", away="NYK",
                status_code=3, home_score=sum(home_q), away_score=sum(away_q),
                **{f"away_q{i+1}": v for i, v in enumerate(away_q)},
                **{f"home_q{i+1}": v for i, v in enumerate(home_q)})


class FakeConnection:
    """Track only database operations issued by the settlement routine."""
    def __init__(self, pending):
        self.pending = pending
        self.calls = []
        self.updates = []
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, args):
        self.calls.append((sql, args))
        if "UPDATE " in sql:
            self.updates.append(args)
            self.rowcount = len(args[1])
        return self

    def fetchall(self):
        return self.pending

    def commit(self):
        pass


class QuarterBatchTests(unittest.TestCase):
    def run_with(self, rows, pending):
        conn = FakeConnection(pending)
        with patch("tracker_postgres.connect", return_value=conn), patch("tracker_postgres.init_remote"):
            n = remote_settle_quarters("unused", pd.DataFrame(rows), settled_at=NOW)
        return conn, n

    def test_only_pending_keys_of_complete_final_matches_are_sent(self):
        rows = [final(str(1000+i)) for i in range(448)]
        invalid = final("9001")
        invalid["home_score"] += 8  # overtime/not four-quarter total
        rows.extend([invalid, final("9002", start=NOW+pd.Timedelta(hours=1))])
        conn, n = self.run_with(rows, [("1001", 2), ("1001", 2),
                                       ("1004", 3), ("9001", 1), ("9002", 1),
                                       ("9999", 1)])
        self.assertEqual(n, 2)
        self.assertEqual(len(conn.calls), 2)  # one SELECT, one UPDATE, not 4*448
        _, gids, q, away, home, _ = conn.updates[0]
        self.assertEqual(list(zip(gids,q,away,home)),
                         [("1001",2,26,27),("1004",3,24,29)])
        sql = conn.calls[-1][0]
        for predicate in ("f.away_actual IS NULL", "f.home_actual IS NULL",
                          "f.settled_at_utc IS NULL", "f.forecast_time_utc < f.start_utc",
                          "f.start_utc <= %s"):
            self.assertIn(predicate, sql)
        self.assertNotIn("1001", sql)  # values are parameters

    def test_large_pending_batch_is_bounded(self):
        rows = [final(str(1000+i)) for i in range(70)]
        pending = [(r["game_id"],q) for r in rows for q in range(1,5)]
        conn, n = self.run_with(rows, pending)
        self.assertEqual(n, 280)
        self.assertEqual([len(x[1]) for x in conn.updates],
                         [QUARTER_SETTLEMENT_BATCH_SIZE, 280-QUARTER_SETTLEMENT_BATCH_SIZE])

    def test_empty_pending_performs_no_update(self):
        conn, n = self.run_with([final("123")], [])
        self.assertEqual(n, 0)
        self.assertEqual(len(conn.calls), 1)
        self.assertEqual(conn.updates, [])

    def test_invalid_finals_never_open_database(self):
        bad = final("123")
        bad["home_score"] = 120
        with patch("tracker_postgres.connect") as connect:
            self.assertEqual(remote_settle_quarters("unused", pd.DataFrame([bad]), settled_at=NOW), 0)
        connect.assert_not_called()


@unittest.skipUnless(os.environ.get("HOOPZARO_TRACKER_LOCAL_PG_TEST")=="1",
                     "requires explicitly enabled local PostgreSQL fixture")
class QuarterBatchPostgresTests(unittest.TestCase):
    def test_real_postgres_updates_all_models_once_and_preserves_old_actuals(self):
        from tracker_postgres import connect, init_remote
        gid = str(uuid4().int % 10**18 + 10**18)
        bad_gid = str(int(gid)+1)
        start = NOW-pd.Timedelta(hours=8)
        captured = start-pd.Timedelta(hours=2)
        start_future = NOW+pd.Timedelta(hours=1)
        with connect(LOCAL_DSN) as conn:
            init_remote(conn)
            insert = """
                INSERT INTO bestbets_quarter_forecasts
                (game_id, model_id, quarter, season, forecast_time_utc, start_utc,
                 away, home, away_points, home_points, away_win_pct, home_win_pct,
                 tie_pct, away_sample, home_sample, source,
                 away_actual, home_actual, settled_at_utc)
                VALUES (%s,%s,%s,'2026-27',%s,%s,'NYK','BOS',25,27,45,50,5,10,10,
                        'fixture',%s,%s,%s)
            """
            fixture_rows = [
                (gid,"fixture_a",1,captured,start,None,None,None),
                (gid,"fixture_b",1,captured,start,None,None,None),
                (gid,"fixture_a",2,captured,start,25,26,NOW-pd.Timedelta(days=1)),
                (gid,"fixture_a",3,captured,start,24,None,None),  # partial actual, immutable
                (gid,"fixture_a",4,start,start,None,None,None),  # late forecast
                (gid,"fixture_future",4,captured,start_future,None,None,None),
                (gid,"fixture_marked",4,captured,start,None,None,NOW-pd.Timedelta(days=1)),
                (bad_gid,"fixture_bad",1,captured,start,None,None,None),
            ]
            for row in fixture_rows:
                conn.execute(insert,row)
            conn.commit()
        bad = final(bad_gid, start=start)
        bad["home_score"] += 6
        event = final(gid,start=start)
        finals = pd.DataFrame([event,bad])
        self.assertEqual(remote_settle_quarters(LOCAL_DSN, finals, settled_at=NOW),2)
        modified = final(gid,start=start,away_q=(30,21,24,25))
        self.assertEqual(remote_settle_quarters(LOCAL_DSN,pd.DataFrame([modified,bad]),settled_at=NOW),0)
        with connect(LOCAL_DSN) as conn:
            rows = conn.execute("""SELECT model_id, quarter, away_actual, home_actual,
                                          away_points, home_points
                FROM bestbets_quarter_forecasts WHERE game_id=%s ORDER BY model_id, quarter""",
                (gid,)).fetchall()
            bad_row=conn.execute("""SELECT away_actual,home_actual
                FROM bestbets_quarter_forecasts WHERE game_id=%s""",(bad_gid,)).fetchone()
        self.assertEqual(rows,[("fixture_a",1,25,28,25.,27.),
                               ("fixture_a",2,25,26,25.,27.),
                               ("fixture_a",3,24,None,25.,27.),
                               ("fixture_a",4,None,None,25.,27.),
                               ("fixture_b",1,25,28,25.,27.),
                               ("fixture_future",4,None,None,25.,27.),
                               ("fixture_marked",4,None,None,25.,27.)])
        self.assertEqual(bad_row,(None,None))


if __name__=="__main__":
    unittest.main()
