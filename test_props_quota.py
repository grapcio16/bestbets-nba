from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from props_quota import PropsQuota, QuotaUsed, warsaw_day


class PropsQuotaTests(unittest.TestCase):
    def setUp(self):
        path = tempfile.TemporaryDirectory()
        self.addCleanup(path.cleanup)
        self.store = PropsQuota(b"k" * 32, local_path=Path(path.name) / "quota.sqlite3")
        self.before = warsaw_day(datetime(2026, 12, 12, 22, 59, tzinfo=timezone.utc))
        self.after = warsaw_day(datetime(2026, 12, 12, 23, 0, tzinfo=timezone.utc))

    def test_concurrent_sessions_only_run_one_successful_analysis(self):
        claimed, proceed = Event(), Event()

        def first_analysis():
            claimed.set()
            self.assertTrue(proceed.wait(2))
            return "first"

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.store.run, "issuer|free", self.before, first_analysis)
            self.assertTrue(claimed.wait(2))
            second = pool.submit(self.store.run, "issuer|free", self.before,
                                 lambda: self.fail("Duplicate analysis ran"))
            proceed.set()
            self.assertEqual(first.result(timeout=3), "first")
            with self.assertRaises(QuotaUsed):
                second.result(timeout=3)
        self.assertEqual(self.store.remaining("issuer|free", self.before), 0)

    def test_streamlit_authorizes_free_once_and_keeps_paid_sections_private(self):
        import bestbets_custom_screen as app

        roles = ["free", "free", "admin", "admin", "premium", "premium", "free", "guest"]
        actions = ["search"] * len(roles)
        session, packets = {}, []

        def component(**kwargs):
            packets.append(kwargs["payload"])
            index = len(packets) - 1
            if index < len(actions):
                return {"type": actions[index], "id": str(index + 1), "query": "Test over 9.5 points"}
            return None

        with ExitStack() as stack:
            for target, replacements in [
                (app.st, {"session_state": session, "markdown": lambda *a, **k: None,
                          "rerun": lambda: None}),
                (app, {"_cached_brand": lambda: "", "_safe_centre_live": lambda: {},
                       "_cached_admin_tracker_snapshot": lambda _: None,
                       "COMPONENT": component, "configured_quota": lambda: self.store,
                       "warsaw_day": lambda: self.before,
                       "current_role": lambda: roles[min(len(packets), len(roles)-1)],
                       "current_principal": lambda: "issuer|free" if len(packets) < 7 else "guest",
                       "premium_entitled": lambda: roles[len(packets)] in ("admin", "premium")}),
            ]:
                for name, value in replacements.items():
                    stack.enter_context(patch.object(target, name, value))
            research = stack.enter_context(patch.object(app, "_research", return_value={"name":"Test"}))
            for _ in roles:
                app.main()
            self.assertEqual(research.call_count, 5)  # 1 Free, 2 Admin, 2 Premium, 0 guest

        self.assertEqual(packets[1]["props_quota"]["remaining"], 0)
        self.assertEqual(packets[1]["player"]["name"], "Test")
        self.assertFalse(packets[1]["premium_simulation"]["entitled"])
        self.assertIsNone(packets[1]["premium_player_averages"])
        self.assertEqual(packets[2]["props_error_code"], "quota_used")
        self.assertTrue(packets[5]["premium_simulation"]["entitled"])
        self.assertIsNone(packets[6]["player"])  # Downgrade cannot retain a paid result.
        self.assertEqual(self.store.remaining("issuer|free", self.before), 0)
        self.assertIsNone(packets[-1]["player"])

    def test_failure_rolls_back_and_warsaw_midnight_renews_per_account(self):
        def fail():
            raise ValueError("No verified data")

        with self.assertRaises(ValueError):
            self.store.run("issuer|free", self.before, fail)
        self.assertEqual(self.store.remaining("issuer|free", self.before), 1)
        self.assertEqual(self.store.run("issuer|free", self.before, lambda: "ok"), "ok")
        self.assertEqual(self.store.remaining("issuer|other", self.before), 1)
        self.assertEqual(self.store.remaining("issuer|free", self.after), 1)
        self.store.run("issuer|free", self.after, lambda: "tomorrow")
        with self.assertRaises(QuotaUsed):
            self.store.run("issuer|free", self.before, lambda: self.fail("Old day was reopened"))
