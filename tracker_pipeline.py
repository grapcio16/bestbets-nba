"""Opt-in tracker orchestration: forecast first, settle independently.

This is stage isolation in one process, not separate worker processes.
Callbacks are injected so the pipeline can be tested without network or DB.
"""
from __future__ import annotations


def execute_pipeline(*, season, checked_at, schedule_available,
                     team_forecast, player_forecast, quarter_forecast,
                     team_settlement, player_settlement, quarter_settlement,
                     heartbeat, cache_summary=None, model_battle=None, battle_settlement=None):
    report = {"season": season, "checked_at_utc": checked_at,
              "storage": "PostgreSQL", "pipeline_stages": {},
              "player_tracking": {}, "quarter_tracking": {}}
    stages = report["pipeline_stages"]

    def run(name, callback):
        try:
            value = callback()
        except Exception as exc:
            stages[name] = {"status": "failed", "error_type": type(exc).__name__}
            return False, None
        stages[name] = {"status": "completed"}
        return True, value

    def skip(name, reason):
        stages[name] = {"status": "skipped", "reason": reason}

    if schedule_available:
        team_ok, data = run("team_forecast", team_forecast)
        if team_ok:
            report.update(data)
        player_ok, data = run("player_forecast", player_forecast)
        if player_ok:
            report["player_tracking"].update(data)
        else:
            report["player_tracking"]["status"] = "temporarily_unavailable"
        if team_ok:
            quarter_ok, data = run("quarter_forecast", quarter_forecast)
            if quarter_ok:
                report["quarter_tracking"].update(data)
            else:
                report["quarter_tracking"]["status"] = "temporarily_unavailable"
        else:
            skip("quarter_forecast", "parent_team_forecast_failed")
            report["quarter_tracking"]["status"] = "parent_unavailable"
    else:
        for name in ("team_forecast", "player_forecast", "quarter_forecast"):
            skip(name, "schedule_unavailable")
        report["player_tracking"]["status"] = "schedule_unavailable"
        report["quarter_tracking"]["status"] = "schedule_unavailable"

    if model_battle is not None:
        if schedule_available:
            ok, value = run("model_battle", model_battle)
            if ok:
                report["model_battle"] = value
        else:
            skip("model_battle", "schedule_unavailable")

    # Always attempt settlement, even if a forecast stage or schedule failed.
    ok, value = run("team_settlement", team_settlement)
    if ok:
        report["matched_forecast_rows_settled"] = value
    ok, value = run("player_settlement", player_settlement)
    if ok:
        report["player_tracking"]["player_rows_settled"] = value
    else:
        report["player_tracking"]["status"] = "temporarily_unavailable"
    ok, value = run("quarter_settlement", quarter_settlement)
    if ok:
        report["quarter_tracking"]["quarter_rows_settled"] = value
    if battle_settlement is not None:
        ok, value = run("battle_settlement", battle_settlement)
        if ok:
            report["battle_rows_settled"] = value
    if cache_summary is not None:
        ok, value = run("cache_summary", cache_summary)
        if ok:
            report["final_boxscore_cache"] = value

    report["pipeline_status"] = ("complete" if all(
        stage["status"] == "completed" for stage in stages.values()) else "partial")
    ok, value = run("heartbeat", lambda: heartbeat(report))
    report["monitoring"] = value if ok else {"recorded": False}
    if not ok or not isinstance(value, dict) or value.get("recorded") is not True:
        report["pipeline_status"] = "partial"
    return report
