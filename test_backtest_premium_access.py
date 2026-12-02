"""Administrator-only model reports through the wrapper and component handler."""
from types import SimpleNamespace
from unittest.mock import patch

import bestbets_custom_screen as screen
from bestbets_simulations_canvas import backtest_for_admin
from test_centre_bootstrap import SAMPLE


def test_permission_controls_historical_model_report():
    for role in ("guest", "free", "premium"):
        with (patch("bestbets_simulations_canvas.current_role", return_value=role),
              patch("bestbets_simulations_canvas._cached_walkforward_report") as cached):
            assert "administratora" in backtest_for_admin()["error"]
            cached.assert_not_called()

    research = {
        "season": "2026-27", "games": 40,
        "max_games": 40, "models": [
            {"key": "old", "total_mae": 14.0, "team_mae": 10.0,
             "winner_accuracy_pct": 55.0, "brier": .24},
            {"key": "new", "total_mae": 13.0, "team_mae": 9.0,
             "winner_accuracy_pct": 57.5, "brier": .23},
            {"key": "enriched", "total_mae": 12.0, "team_mae": 8.0,
             "winner_accuracy_pct": 60.0, "brier": .22},
            {"key": "v75", "total_mae": 12.0, "team_mae": 8.0,
             "winner_accuracy_pct": 60.0, "brier": .22},
        ],
        "roi_available": False, "odds_available": False,
        "limitation": "Historical offline research core only",
    }
    with (patch("bestbets_simulations_canvas.current_role", return_value="admin"),
          patch("bestbets_simulations_canvas._season_at",
                return_value="2026-27") as season,
          patch("bestbets_simulations_canvas._cached_walkforward_report",
                return_value=research) as cached):
        result = backtest_for_admin()
        assert result == research
        season.assert_called_once()
        cached.assert_called_once_with("2026-27")
        assert not result["roi_available"] and not result["odds_available"]


def run_screen(session, role, principal="account-A", event=None):
    sent = []

    def component(**kwargs):
        sent.append(kwargs["payload"])
        return event

    with (
        patch.object(screen.st, "session_state", session),
        patch.object(screen.st, "markdown"),
        patch.object(screen.st, "rerun"),
        patch.object(screen.st, "logout") as logout,
        patch.object(screen.st, "user", SimpleNamespace(is_logged_in=role != "guest")),
        patch.object(screen, "auth_configured", return_value=True),
        patch.object(screen, "current_principal", return_value=principal),
        patch.object(screen, "premium_entitled", return_value=role in ("premium", "admin")),
        patch.object(screen, "current_role", return_value=role),
        patch.object(screen, "auth_context", return_value={"role": role}),
        patch.object(screen, "_cached_brand", return_value=""),
        patch.object(screen, "_safe_centre_live", return_value=SAMPLE),
        patch.object(screen, "COMPONENT", side_effect=component),
        patch.object(screen, "backtest_for_admin", return_value={"season": "test-only"}) as backtest,
        patch("tracker_storage.tracker_backend", return_value={"remote": False}) as tracker,
        patch("usage_analytics_pilot.enabled", return_value=False),
        patch("usage_analytics_pilot.refresh_consent"),
        patch("usage_analytics_pilot.audience_available", return_value=False),
    ):
        screen.main()
    return sent[0], backtest, tracker, logout


def admin_event(action, epoch=7):
    return {"type": action, "id": action+"-test", "session_epoch": epoch}


def test_unauthorized_roles_keep_all_private_reports_out_of_the_component():
    for role in ("guest", "free", "premium"):
        for action in ("admin_model_backtest", "admin_report", "premium_sim_backtest"):
            session = {
                "bb10_premium_principal": "account-A", "bb10_identity_epoch": 7,
                "bb10_admin_backtest": {"private": "history"},
                "bb10_admin_report": {"private": "tracker"},
                "bb10_premium_backtest": {"private": "legacy"},
            }
            event = {**admin_event(action), "role": "admin"}
            payload, backtest, tracker, _ = run_screen(session, role, event=event)
            assert payload["admin_backtest"] is None and payload["admin_report"] is None
            assert "backtest" not in payload["premium_simulation"]
            assert "tracker_snapshot" not in payload["premium_simulation"]
            for key in ("bb10_admin_backtest", "bb10_admin_report", "bb10_premium_backtest"):
                assert key not in session
            backtest.assert_not_called()
            tracker.assert_not_called()


def test_admin_reads_on_demand_and_only_during_the_current_session():
    session = {"bb10_premium_principal": "account-A", "bb10_identity_epoch": 7}
    _, backtest, tracker, _ = run_screen(session, "admin")
    backtest.assert_not_called()
    tracker.assert_not_called()

    _, backtest, tracker, _ = run_screen(session, "admin", event=admin_event("admin_model_backtest"))
    backtest.assert_called_once_with()
    tracker.assert_not_called()
    assert run_screen(session, "admin")[0]["admin_backtest"] == {"season": "test-only"}

    _, backtest, tracker, _ = run_screen(session, "admin", event=admin_event("admin_report"))
    backtest.assert_not_called()
    tracker.assert_called_once_with()
    assert run_screen(session, "admin")[0]["admin_report"]["status"] == "setup_required"

    for invalid_epoch in (7, "8", True, None):
        for action in ("admin_report", "admin_model_backtest"):
            session.pop("bb10_last_event", None)
            payload, backtest, tracker, _ = run_screen(
                session, "admin", principal="account-B", event=admin_event(action, invalid_epoch),
            )
            assert payload["auth"]["session_epoch"] == 8
            assert payload["admin_backtest"] is None and payload["admin_report"] is None
            backtest.assert_not_called()
            tracker.assert_not_called()


def test_logout_evicts_private_session_state():
    session = {
        "bb10_premium_principal": "account-A", "bb10_identity_epoch": 7,
        "bb10_admin_backtest": {"private": "history"},
        "bb10_admin_report": {"private": "tracker"},
        "bb10_admin_report_at": 45.0,
    }
    _, _, _, logout = run_screen(session, "admin", event=admin_event("auth_logout"))
    logout.assert_called_once_with()
    for key in ("bb10_admin_backtest", "bb10_admin_report", "bb10_admin_report_at"):
        assert key not in session


if __name__ == "__main__":
    test_permission_controls_historical_model_report()
    test_unauthorized_roles_keep_all_private_reports_out_of_the_component()
    test_admin_reads_on_demand_and_only_during_the_current_session()
    test_logout_evicts_private_session_state()
    print("Admin Model Performance: four roles, private session state, and on-demand server access OK")
