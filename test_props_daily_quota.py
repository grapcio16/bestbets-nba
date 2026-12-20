"""Daily quota concurrency and expiry with disposable PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import hmac
import os
from pathlib import Path
from threading import Event
import unittest
from unittest.mock import patch

import psycopg

from props_daily_quota import (
    DailyPropsQuota, DailyPropsUnavailable, DailyPropsUsed, configured_daily_quota,
    scope_daily_props_result, warsaw_quota_day,
)

OWNER = "postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_props_fixture"
APP = "postgresql://hz_props_quota_app:fixture@127.0.0.1:5432/hoopzaro_props_fixture"
SECRET = b"test-only-quota-key-with-no-production-data"


def init_quota_fixture():
    migration = Path(__file__).with_name("migrations") / "20261129_free_props_daily.sql"
    with psycopg.connect(OWNER) as conn:
        conn.execute(migration.read_text())


class ConfigTests(unittest.TestCase):
    def test_disabled_with_incomplete_configuration(self):
        env = {
            "HOOPZARO_PROPS_QUOTA_ENABLED": "true",
            "HOOPZARO_PROPS_QUOTA_DATABASE_URL": APP,
            "HOOPZARO_PROPS_QUOTA_HMAC_KEY": "too-short",
        }
        with patch.dict(os.environ, env, clear=True):
            self.assertIsNone(configured_daily_quota())
        env["HOOPZARO_PROPS_QUOTA_HMAC_KEY"] = SECRET.decode()
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(configured_daily_quota(), DailyPropsQuota(APP, SECRET))


class ResultScopeTests(unittest.TestCase):
    def test_free_result_only_serializes_the_analyzed_market(self):
        for market, other in (("PTS", "REB"), ("FG3A", "MIN"), ("MIN", "FG3A")):
            with self.subTest(market=market):
                game = {"date": "2026-11-20", "matchup": "BOS @ ATL", "venue": "A", market: 0, other: 6}
                result = {"name": "Test Athlete", "market": market, "games": [game]}
                scoped = scope_daily_props_result(result)
                self.assertEqual(scoped["analysis_scope"], "single")
                self.assertEqual(scoped["games"], [{key: game[key] for key in ("date", "matchup", "venue", market)}])
                self.assertEqual(scoped["name"], result["name"])
                self.assertIn(other, game)


@unittest.skipUnless(os.environ.get("HOOPZARO_CI_DISPOSABLE_PG") == "true", "fixture PostgreSQL required")
class QuotaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.quota = DailyPropsQuota(APP, SECRET)
        init_quota_fixture()

    def setUp(self):
        with psycopg.connect(OWNER) as conn:
            conn.execute("TRUNCATE public.hz_props_free_daily")

    def test_second_request_and_anonymous_fail(self):
        self.assertEqual(self.quota.run("issuer|alice", str.upper, "test"), "TEST")
        with self.assertRaises(DailyPropsUsed):
            self.quota.run("issuer|alice", str.lower, "test")
        with self.assertRaises(DailyPropsUnavailable):
            self.quota.run("guest", str.lower, "test")
        self.assertEqual(self.quota.run("issuer|bob", str.upper, "test"), "TEST")

    def test_next_warsaw_day_and_hashed_identifier(self):
        principal = "issuer|yesterday"
        self.quota.run(principal, str.upper, "test")
        expected = hmac.new(SECRET, principal.encode(), sha256).hexdigest()
        with psycopg.connect(OWNER) as conn:
            self.assertEqual(conn.execute("SELECT account_id FROM hz_props_free_daily").fetchone()[0], expected)
            conn.execute("UPDATE hz_props_free_daily SET quota_day = quota_day - 1")
        self.assertEqual(self.quota.run(principal, str.upper, "new day"), "NEW DAY")

    def test_failed_analysis_releases_slot(self):
        with self.assertRaises(ValueError):
            self.quota.run("issuer|failure", int, "bad number")
        self.assertEqual(self.quota.run("issuer|failure", int, "123"), 123)

    def test_missing_market_sample_refunds_the_slot(self):
        principal = "issuer|missing-sample"
        result = {"market": "FG3A", "games": [{"FG3A": None, "MIN": 30}]}
        with self.assertRaisesRegex(ValueError, "Brak potwierdzonych występów"):
            self.quota.run_with_receipt(principal, scope_daily_props_result, result)
        result["games"][0]["FG3A"] = 0
        saved = self.quota.run_with_receipt(principal, scope_daily_props_result, result)
        self.assertEqual(saved.day, warsaw_quota_day())
        self.assertEqual(saved.analysis["games"][0]["FG3A"], 0)

    def test_previous_day_reservation_cannot_complete_as_todays_result(self):
        principal = "issuer|rollover"

        def arrive_after_midnight(query):
            with psycopg.connect(OWNER) as conn:
                conn.execute("UPDATE hz_props_free_daily SET quota_day = quota_day - 1")
            return query

        with self.assertRaises(DailyPropsUnavailable):
            self.quota.run_with_receipt(principal, arrive_after_midnight, "old")
        saved = self.quota.run_with_receipt(principal, str.upper, "new")
        self.assertEqual(saved.analysis, "NEW")
        self.assertEqual(saved.day, warsaw_quota_day())

    def test_parallel_request_cannot_run_second_analysis(self):
        started = Event()
        finish = Event()

        def slow(query):
            started.set()
            if not finish.wait(timeout=5):
                raise TimeoutError()
            return query

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.quota.run, "issuer|parallel", slow, "first")
            try:
                self.assertTrue(started.wait(timeout=5))
                self.assertEqual(self.quota.status("issuer|parallel")[0], 0)
                with self.assertRaises(DailyPropsUsed):
                    self.quota.run("issuer|parallel", self.fail, "should not run")
            finally:
                finish.set()
            self.assertEqual(first.result(timeout=5), "first")

    def test_expired_reservation_cannot_confirm_after_a_new_analysis(self):
        principal = "issuer|stale"
        started = Event()
        finish = Event()

        def slow(query):
            started.set()
            if not finish.wait(timeout=5):
                raise TimeoutError()
            return query

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.quota.run, principal, slow, "stale result")
            try:
                self.assertTrue(started.wait(timeout=5))
                with psycopg.connect(OWNER) as conn:
                    conn.execute("""
                        UPDATE public.hz_props_free_daily
                        SET expires_at = CURRENT_TIMESTAMP - interval '1 second'
                        WHERE account_id = %s
                    """, (self.quota._account_id(principal),))
                self.assertEqual(self.quota.status(principal)[0], 1)
                self.assertEqual(self.quota.run(principal, str.upper, "new result"), "NEW RESULT")
            finally:
                finish.set()
            with self.assertRaises(DailyPropsUnavailable):
                first.result(timeout=5)
        self.assertEqual(self.quota.status(principal)[0], 0)
        with self.assertRaises(DailyPropsUsed):
            self.quota.run(principal, self.fail, "should not run")


if __name__ == "__main__":
    unittest.main()
