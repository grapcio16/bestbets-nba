import unittest
from unittest.mock import patch
import pandas as pd
from tracker_automation import _coverage, _fresh_read, _schedule_lag


class CoverageTests(unittest.TestCase):
    def test_missing_and_unsettled_by_model(self):
        rows = [("1", "auto_legacy_v72", False), ("1", "auto_context_full_v75", True)]
        audit = _coverage({"1", "2"}, {"3", "4"}, {"4"}, rows, False)
        self.assertEqual(audit["unsettled_finals"], [("1", "auto_legacy_v72")])
        self.assertEqual(audit["missing_by_model"]["auto_context_full_v75"], ["2", "4"])
        self.assertEqual(audit["missing_by_model"]["auto_legacy_v72"], ["2", "3", "4"])
        self.assertNotIn("auto_shadow_home_v76", audit["missing_by_model"])

    @patch("tracker_automation.sleep")
    def test_retry_read_only_and_refuse_stale(self, sleep):
        table = pd.DataFrame([{"game_id": 1}])
        reads = iter([(table, True), (table, False)])
        self.assertFalse(_fresh_read("schedule", lambda: next(reads), lambda stale: not stale)[1])
        sleep.assert_called_once()
        with self.assertRaises(RuntimeError):
            _fresh_read("history", lambda: (table, True), lambda stale: not stale)

    def test_estimated_dispatch_lag_rollover(self):
        self.assertEqual(_schedule_lag(pd.Timestamp("2027-01-02T00:03Z")), 1200)
        self.assertEqual(_schedule_lag(pd.Timestamp("2027-01-02T01:17Z")), 0)
