"""Offline durable-cache tests with mock PostgreSQL and verified source fixtures."""
import unittest
from unittest.mock import MagicMock
import pandas as pd

from tracker_final_cache import FinalBoxscoreCache, complete_payload, game_key, TTL

NOW = pd.Timestamp("2026-12-15T17:00:00Z")
GAME = {"game_id":"401001234","home":"BOS","away":"NYK",
        "home_score":110,"away_score":100,"status_code":3,
        "start_utc":NOW-pd.Timedelta(hours=8)}


def rows():
    return [{"GAME_ID":GAME["game_id"],"GAME_DATE":str(GAME["start_utc"]),
             "PLAYER_NAME":f"Player {i}","PLAYER_ID":str(i),
             "TEAM_ABBREVIATION":team,"MIN":48,"PTS":pts,"REB":4,"AST":2}
            for team,offset,pts in (("BOS",0,22),("NYK",5,20))
            for i in range(offset+1,offset+6)]


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.conn = MagicMock()
        self.conn.__enter__.return_value = self.conn
        self.conn.execute.return_value.fetchone.return_value = None
        self.conn.execute.return_value.rowcount = 1
        self.fetch = MagicMock(return_value=(rows(),set()))
        self.cache = FinalBoxscoreCache("unused",connect=lambda _: self.conn,
                                        fetch=self.fetch,clock=lambda: NOW)
        self.key = game_key(GAME,NOW)

    def test_complete_payload(self):
        p = complete_payload(self.key,rows())
        self.assertEqual(len(p["rows"]),10)
        self.assertEqual(p["game"],self.key)

    def test_invalid_or_partial_payload(self):
        for bad in (rows()[:-1], [dict(r,PTS=1) for r in rows()],
                    [dict(r,PLAYER_ID="1") for r in rows()],
                    [dict(r,MIN=24) for r in rows()]):
            with self.assertRaises(ValueError):
                complete_payload(self.key,bad)

    def test_overtime_minutes_must_match_for_both_teams(self):
        overtime = [dict(r,MIN=53) for r in rows()]
        self.assertEqual(len(complete_payload(self.key,overtime)["rows"]),10)
        overtime[0]["MIN"] = 48
        overtime[1]["MIN"] = 48
        with self.assertRaises(ValueError):
            complete_payload(self.key,overtime)

    def test_verified_hit_needs_no_source_request(self):
        self.conn.execute.return_value.fetchone.return_value = (
            NOW-pd.Timedelta(hours=1),complete_payload(self.key,rows()))
        self.assertEqual(len(self.cache.read_rows(GAME)),10)
        self.fetch.assert_not_called()
        self.assertEqual(self.cache.summary()["hits"],1)
        self.assertEqual(self.cache.summary()["db_hits"],1)

    def test_memory_hit_avoids_db_and_is_not_mutable_by_caller(self):
        first = self.cache.read_rows(GAME)
        first[0]["PTS"] = 999
        self.conn.execute.reset_mock()
        again = self.cache.read_rows(GAME)
        self.assertEqual(again[0]["PTS"],22)
        self.conn.execute.assert_not_called()
        self.fetch.assert_called_once()
        self.assertEqual(self.cache.summary()["memory_hits"],1)

    def test_expired_or_mismatched_cache_refreshes(self):
        p = complete_payload(self.key,rows())
        for at, payload in ((NOW-TTL-pd.Timedelta(seconds=1),p),
                            (NOW-pd.Timedelta(hours=1),dict(p,game={})),
                            (NOW+pd.Timedelta(seconds=1),p)):
            self.conn.execute.return_value.fetchone.return_value = (at,payload)
            # A separate worker starts with empty memory.
            cache = FinalBoxscoreCache("unused",connect=lambda _: self.conn,
                                       fetch=self.fetch,clock=lambda: NOW)
            self.assertEqual(len(cache.read_rows(GAME)),10)
            self.assertEqual(cache.summary()["stored"],1)
        self.assertEqual(self.fetch.call_count,3)

    def test_partial_source_never_persisted(self):
        self.fetch.return_value = (rows()[:-1],set())
        self.assertEqual(len(self.cache.read_rows(GAME)),9)
        self.assertEqual(self.cache.summary()["partial_not_stored"],1)
        self.assertEqual(self.cache.summary()["stored"],0)

    def test_invalid_partial_source_is_never_used_by_models(self):
        invalid = rows()[:-1]
        invalid[0]["PLAYER_ID"] = invalid[1]["PLAYER_ID"]
        self.fetch.return_value = (invalid,set())
        self.assertEqual(self.cache.read_rows(GAME),[])
        self.assertEqual(self.cache.summary()["invalid_source"],1)
        self.assertEqual(self.cache.summary()["stored"],0)

    def test_points_above_final_are_invalid_not_partial(self):
        invalid = rows()
        invalid[0]["PTS"] += 1
        self.fetch.return_value = (invalid,set())
        self.assertEqual(self.cache.read_rows(GAME),[])
        self.assertEqual(self.cache.summary()["invalid_source"],1)

    def test_database_failure_does_not_block_source(self):
        self.conn.execute.side_effect = RuntimeError("private connection")
        self.assertEqual(len(self.cache.read_rows(GAME)),10)
        self.assertEqual(self.cache.summary()["cache_errors"],2)

    def test_invalid_future_fixture_and_live_fixture_rejected(self):
        for g in (dict(GAME,start_utc=NOW+pd.Timedelta(hours=1)),
                  dict(GAME,status_code=2)):
            with self.assertRaises(ValueError):
                self.cache.read_rows(g)
        self.fetch.assert_not_called()

    def test_source_failure_returns_no_fake_rows(self):
        self.fetch.side_effect = RuntimeError("unavailable")
        self.assertEqual(self.cache.read_rows(GAME),[])
        self.assertEqual(self.cache.summary()["source_errors"],1)
        self.assertEqual(self.cache.summary()["stored"],0)


if __name__=="__main__":
    unittest.main()
