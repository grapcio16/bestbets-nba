"""Offline MAP-01A report from an exported, timestamped forecast archive."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from statistics import mean, median

import numpy as np
import pandas as pd

from v8_shadow.evaluation import _compatible, _metrics, _validated
from v8_shadow.engine import MIN_TEAM_GAMES, _observed_history


AUDIT_MODELS = (
    "auto_legacy_v72",
    "auto_research_form_v74",
    "auto_context_full_v75",
    "auto_shadow_home_v76",
    "v8_possessions_shadow_v02",
)


def _clock(value):
    try:
        stamp = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return stamp.tz_convert("UTC") if pd.notna(stamp) and stamp.tzinfo is not None else None


def _archive(rows, source, models, asof):
    recorded = Counter()
    eligible = {}
    issue_field, settlement_field = (
        ("issued_at", "settled_at") if source == "v8" else ("forecast_time_utc", "settled_at_utc")
    )
    for row in rows:
        model = row.get("model_id")
        if model not in models:
            continue
        recorded[model] += 1
        if any(_clock(row.get(field)) is None for field in ("start_utc", issue_field, settlement_field)):
            continue
        report = row.get("report")
        report = report if isinstance(report, dict) else {}
        model_clock = report.get("forecast_time_utc")
        declared = row.get("evidence_cutoff", model_clock)
        cutoff = _clock(declared)
        issued = _clock(row[issue_field])
        if declared is not None and (cutoff is None or cutoff.floor("us") > issued.floor("us")):
            continue
        report_fingerprint = report.get("snapshot_sha256")
        fingerprint = row.get("snapshot_sha256", report_fingerprint)
        if (model_clock is not None and _clock(model_clock) != cutoff
                or report_fingerprint is not None and report_fingerprint != fingerprint):
            continue
        valid = _validated(row, source, asof)
        if valid is None:
            continue
        key = (model, valid["game_id"])
        if key in eligible:
            raise ValueError("duplicate archived forecast in MAP-01 audit")
        valid["map_cutoff"] = cutoff
        valid["snapshot_sha256"] = (
            fingerprint if isinstance(fingerprint, str) and re.fullmatch("[0-9a-f]{64}", fingerprint)
            else None
        )
        eligible[key] = valid
    return recorded, eligible


def _bucket(rows):
    """Classify fixture-level comparison evidence without selecting on outcomes."""
    cutoffs = {row["map_cutoff"] for row in rows}
    if None in cutoffs:
        return "missing_cutoff"
    if len(cutoffs) != 1:
        return "different_cutoff"
    snapshots = {row["snapshot_sha256"] for row in rows}
    if None in snapshots:
        return "missing_snapshot"
    if len(snapshots) != 1:
        return "different_snapshot"
    return "shared_evidence"


def _summary(rows):
    metrics = _metrics(rows)
    if metrics is None:
        return None
    expected = np.array([(r["mean_home"], r["mean_away"]) for r in rows])
    actual = np.array([(r["actual_home"], r["actual_away"]) for r in rows])
    errors = expected - actual
    margin_error = errors[:, 0] - errors[:, 1]
    probability = np.array([r["home_win_pct"] / 100 for r in rows]).clip(1e-6, 1 - 1e-6)
    home_won = actual[:, 0] > actual[:, 1]
    lead = [(_clock(r["start_utc"]) - _clock(r["issued_at"])).total_seconds() / 3600 for r in rows]
    return {
        **metrics,
        "log_loss": round(float(-np.mean(np.where(home_won, np.log(probability), np.log1p(-probability)))), 6),
        "home_points_bias": round(float(errors[:, 0].mean()), 4),
        "away_points_bias": round(float(errors[:, 1].mean()), 4),
        "team_points_rmse": round(float(np.sqrt(np.mean(errors ** 2))), 4),
        "total_points_rmse": round(float(np.sqrt(np.mean(errors.sum(axis=1) ** 2))), 4),
        "margin_mae": round(float(np.abs(margin_error).mean()), 4),
        "margin_rmse": round(float(np.sqrt(np.mean(margin_error ** 2))), 4),
        "margin_bias": round(float(margin_error.mean()), 4),
        "archive_lead_hours": {
            "min": round(min(lead), 4), "mean": round(mean(lead), 4),
            "median": round(median(lead), 4), "max": round(max(lead), 4),
        },
    }


def _elo_probability(home, away):
    return 1 / (1 + 10 ** ((away - home - 65) / 400))


def _baseline_at(row, observed):
    """Score fixed benchmarks using only results observed at the model cutoff."""
    cutoff = row["map_cutoff"]
    home, away = row["home"], row["away"]
    ratings = {}
    scored = {home: [], away: []}
    home_wins = 0
    available = 0
    for game, known_at in observed:
        if known_at > cutoff:
            break
        if game["game_id"] == row["game_id"]:
            continue
        h, a = game["home"], game["away"]
        hs, aws = float(game["home_score"]), float(game["away_score"])
        if hs == aws:
            continue
        available += 1
        outcome = int(hs > aws)
        home_wins += outcome
        if h in scored:
            scored[h].append(hs)
        if a in scored:
            scored[a].append(aws)
        rh, ra = ratings.get(h, 1500), ratings.get(a, 1500)
        change = 20 * (outcome - _elo_probability(rh, ra))
        ratings[h], ratings[a] = rh + change, ra - change
    if min(len(scored[home]), len(scored[away])) < MIN_TEAM_GAMES:
        return None
    naive = {**row, "mean_home": mean(scored[home]), "mean_away": mean(scored[away]),
             "home_win_pct": 100 * (home_wins + 1) / (available + 2),
             "scenario_home": None, "scenario_away": None, "report": {}}
    return naive, _elo_probability(ratings[home], ratings[away])


def _benchmark_report(shared, by_model, models, boxscores, asof):
    observed = sorted(_observed_history(boxscores, asof), key=lambda item: (item[1], item[0]["game_id"]))
    naive = []
    elo = []
    included = []
    for gid in shared:
        row = by_model[models[0]][gid]
        baseline = _baseline_at(row, observed)
        if baseline is None:
            continue
        naive_row, elo_p = baseline
        naive.append(naive_row)
        elo.append((elo_p, int(row["actual_home"] > row["actual_away"])))
        included.append(gid)
    naive_metrics = _summary(naive)
    if naive_metrics is not None:
        # These offline benchmarks have evidence cutoffs but no archive issue time.
        naive_metrics.pop("archive_lead_hours")
    elo_metrics = None
    if elo:
        probability, outcome = np.array(elo).T
        clipped = probability.clip(1e-6, 1 - 1e-6)
        hit = np.where(probability == .5, .5, (probability > .5) == outcome)
        elo_metrics = {
            "n": len(elo),
            "winner_hit_pct": round(float(100 * hit.mean()), 2),
            "brier": round(float(np.mean((probability - outcome) ** 2)), 4),
            "log_loss": round(float(-np.mean(np.where(outcome, np.log(clipped), np.log1p(-clipped)))), 6),
        }
    return {
        "n": len(included),
        "missing_benchmark_history_n": len(shared) - len(included),
        "team_scoring_average": naive_metrics,
        "fixed_elo": elo_metrics,
        "models_on_benchmark_sample": {
            model: _summary([by_model[model][gid] for gid in included]) for model in models
        },
    }


def evaluate_map01(*, v8_rows, v7_rows, asof, models=AUDIT_MODELS, boxscores=()):
    """Separate historical fixture overlap from equal-cutoff, equal-input results."""
    asof = _clock(asof)
    models = tuple(models)
    if asof is None or len(models) < 2 or len(set(models)) != len(models):
        raise ValueError("an explicit audit clock and distinct model IDs are required")
    v8_recorded, v8 = _archive(v8_rows, "v8", models, asof)
    v7_recorded, v7 = _archive(v7_rows, "v7", models, asof)
    if v8.keys() & v7.keys():
        raise ValueError("model/fixture appears in both source archives")
    observed = {**v8, **v7}
    by_model = {model: {gid: r for (m, gid), r in observed.items() if m == model} for model in models}
    fixture_ids = set().union(*(set(rows) for rows in by_model.values()))
    exclusion = Counter()
    shared = []
    matched = []
    for gid in sorted(fixture_ids):
        rows = [by_model[model].get(gid) for model in models]
        if any(row is None for row in rows):
            exclusion["missing_model"] += 1
            continue
        if not all(_compatible(rows[0], row) for row in rows[1:]):
            exclusion["fixture_or_final_mismatch"] += 1
            continue
        matched.append(gid)
        reason = _bucket(rows)
        if reason == "shared_evidence":
            shared.append(gid)
        else:
            exclusion[reason] += 1

    recorded = v8_recorded + v7_recorded
    return {
        "mode": "offline_archive_diagnostic",
        "asof": asof.isoformat(),
        "fixture_union_n": len(fixture_ids),
        "by_model": {
            model: {"archived_n": recorded[model], "eligible_settled_n": len(by_model[model])}
            for model in models
        },
        "excluded_from_shared_evidence": {
            key: exclusion[key] for key in (
                "missing_model", "fixture_or_final_mismatch", "missing_cutoff",
                "different_cutoff", "missing_snapshot", "different_snapshot",
            )
        },
        "common_fixture": {
            "n": len(matched),
            "metrics_by_model": {model: _summary([by_model[model][gid] for gid in matched]) for model in models},
        },
        "same_cutoff_and_snapshot": {
            "n": len(shared),
            "metrics_by_model": {model: _summary([by_model[model][gid] for gid in shared]) for model in models},
        },
        "offline_benchmarks": _benchmark_report(shared, by_model, models, boxscores, asof),
        "unavailable_from_team_score_archive": [
            "pace", "lineups", "minutes", "player_rates", "quarter_draws",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="JSON with v8_rows, v7_rows and an explicit asof")
    args = parser.parse_args()
    report = evaluate_map01(**json.loads(args.archive.read_text(encoding="utf-8")))
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
