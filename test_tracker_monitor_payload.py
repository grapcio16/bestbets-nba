"""Verify tracker monitor is delivered only to the authorized admin component."""
from contextlib import ExitStack
from unittest import TestCase
from unittest.mock import patch

from test_v12_free_props import render, session


class TrackerMonitorPayloadTest(TestCase):
    def test_monitor_payload_and_role_boundary(self):
        principal = "fixture-issuer|monitor-account"
        monitor = {"last_run_utc": "2026-12-08 08:27", "team": {"saved": 521}}
        backend = {"remote": True, "url": "synthetic"}
        with ExitStack() as stack:
            for name, result in (
                ("tracker_storage.tracker_backend", backend),
                ("tracker_storage.read", None),
                ("tracker_storage.read_players", None),
                ("tracker_storage.read_quarters", None),
                ("admin_model_performance.build_model_report", {"models": [{"id": "test"}]}),
                ("admin_model_performance.build_quarter_report", {"models": []}),
                ("player_simulation_tracker.player_model_report", {"models": []}),
            ):
                stack.enter_context(patch(name, return_value=result))
            status = stack.enter_context(patch("tracker_storage.tracker_status", return_value=monitor))
            state = session(principal, "admin")
            event = {"type": "admin_report", "id": "monitor-1", "session_epoch": 4}
            render(state, principal, "admin", event)
            status.assert_called_once()
            self.assertEqual(render(state, principal, "admin")["admin_report"]["tracker_monitor"], monitor)
            status.reset_mock()
            free = render(session(principal, "free"), principal, "free", event)
            self.assertIsNone(free["admin_report"])
            status.assert_not_called()
            state = session(principal, "admin")
            status.side_effect = RuntimeError("fixture failure")
            render(state, principal, "admin", event)
            report = render(state, principal, "admin")["admin_report"]
            self.assertTrue(report["models"])
            self.assertIn("error", report["tracker_monitor"])
