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

from props_daily_quota import DailyPropsQuota, DailyPropsUnavailable, DailyPropsUsed, configured_daily_quota

OWNER = "postgresql://postgres:fixture@127.0.0.1:5432/hoopzaro_props_fixture"
APP = "postgresql://hz_props_quota_app:fixture@127.0.0.1:5432/hoopzaro_props_fixture"
SECRET = b"test-only-quota-key-with-no-production-data"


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


@unittest.skipUnless(os.environ.get("HOOPZARO_CI_DISPOSABLE_PG") == "true", "fixture PostgreSQL required")
class QuotaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.quota = DailyPropsQuota(APP, SECRET)
        migration = Path(__file__).with_name("migrations") / "20261129_free_props_daily.sql"
        with psycopg.connect(OWNER) as conn:
            conn.execute(migration.read_text())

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
                with self.assertRaises(DailyPropsUsed):
                    self.quota.run("issuer|parallel", self.fail, "should not run")
            finally:
                finish.set()
            self.assertEqual(first.result(timeout=5), "first")


if __name__ == "__main__":
    unittest.main()
