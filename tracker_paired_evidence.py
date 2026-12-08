"""Read-only evidence for complete same-cycle, pregame forecast triplets.

These IDs are internal evidence copies, not new public models. Historical
independent forecasts remain immutable and are never substituted into a
paired cohort.
"""
from __future__ import annotations

import pandas as pd

PAIRED_MODEL_IDS = {
    "auto_legacy_v72": "auto_paired_legacy_v72",
    "auto_research_form_v74": "auto_paired_research_form_v74",
    "auto_context_full_v75": "auto_paired_context_full_v75",
}


def paired_cutoff_report(frame, *, min_lead_minutes=15):
    """Report only complete settled triplets with identical capture times.

    Same persisted timestamp and fixture identity establish a common worker
    cycle, not an independently verified provider snapshot. This descriptive
    report never claims a calibrated model or a release decision.
    """
    from performance_tracker import performance_metrics

    if type(min_lead_minutes) is not int or min_lead_minutes < 15:
        raise ValueError("A pregame cutoff must be at least 15 minutes.")
    empty = {"games": 0, "models": [], "cutoff_minutes": min_lead_minutes,
             "same_capture_required": True, "rejected_games": 0}
    required = {"game_id", "model_id", "season", "forecast_time_utc", "start_utc",
                "settled_at_utc", "away", "home", "away_score", "home_score",
                "away_points", "home_points", "away_win_pct", "home_win_pct"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        return empty
    selected = frame[frame["model_id"].isin(PAIRED_MODEL_IDS.values())].copy()
    if selected.empty:
        return empty
    accepted = []
    rejected = 0
    for _, group in selected.groupby(["season", "game_id"], dropna=False):
        if len(group) != 3 or set(group["model_id"]) != set(PAIRED_MODEL_IDS.values()):
            rejected += 1
            continue
        captured = pd.to_datetime(group["forecast_time_utc"], utc=True, errors="coerce")
        start = pd.to_datetime(group["start_utc"], utc=True, errors="coerce")
        settled = pd.to_datetime(group["settled_at_utc"], utc=True, errors="coerce")
        if (captured.isna().any() or start.isna().any() or settled.isna().any()
                or captured.nunique() != 1 or start.nunique() != 1
                or (captured > start - pd.Timedelta(minutes=min_lead_minutes)).any()
                or (settled < start).any()
                or group[["home", "away", "home_score", "away_score"]].isna().any().any()
                or len(group[["home", "away", "home_score", "away_score"]].drop_duplicates()) != 1):
            rejected += 1
            continue
        verified = [performance_metrics(group[group["model_id"] == model])[0]
                    for model in PAIRED_MODEL_IDS.values()]
        if any(len(rows) != 1 for rows in verified):
            rejected += 1
            continue
        accepted.append(group)
    if not accepted:
        return {**empty, "rejected_games": rejected}
    cohort = pd.concat(accepted, ignore_index=True)
    if cohort.duplicated(["model_id", "game_id"]).any():
        return {**empty, "rejected_games": rejected + len(accepted)}
    models = []
    for model, evidence_id in PAIRED_MODEL_IDS.items():
        _, metrics = performance_metrics(cohort[cohort["model_id"] == evidence_id])
        models.append({"id": model, "metrics": metrics})
    # The caller normally passes one season. Refuse ambiguous repeated IDs
    # rather than silently reporting unequal denominators across seasons.
    if any(row["metrics"]["games"] != len(accepted) for row in models):
        return {**empty, "rejected_games": rejected + len(accepted)}
    return {**empty, "games": len(accepted), "models": models,
            "rejected_games": rejected}
