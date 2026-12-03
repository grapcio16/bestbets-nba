"""V8.03 research-only factorized pace/efficiency model.

Shares validated input and final-score mechanics with V8.02, but fits a
different target. No historical settled shadow forecast is used for tuning.
"""
from functools import lru_cache, partial
from hashlib import sha256
import numpy as np
import pandas as pd

from v8_shadow.engine import (
    LEAD, MIN_TRAIN, MIN_HOLDOUT, _feature_row, _observed_history,
    _observed_training_cases, _holdout_fit_indices, _time, _ridge_fit,
    _predict, _scenario, _resolve_overtime_draws,
)
from v8_shadow.opponent_context import opponent_feature_row

VERSION = "v8_possessions_shadow_v03"
OPPONENT_VERSION = "v8_possessions_v803_opponent_v01"
STRENGTH_VERSION = "v8_possessions_v803_strength_v01"
PACE_VERSION = "v8_possessions_v803_pace_v01"
CONTEXT_LABELS = {
    VERSION: "model",
    OPPONENT_VERSION: "with pooled opponents",
    STRENGTH_VERSION: "with pooled strength only",
    PACE_VERSION: "with pooled pace only",
}
ALPHA = 24.0


def _vector(row):
    return np.r_[row["x"], row["league_pace"], row["league_off"]]


def _targets(game):
    pace = (float(game["home_poss"]) + float(game["away_poss"])) / 2
    return np.array([pace, 100 * float(game["home_score"]) / pace,
                     100 * float(game["away_score"]) / pace])


def _points(targets):
    targets = np.asarray(targets)
    return targets[..., 0, None] * targets[..., 1:] / 100


def _examples(history, feature_row=None):
    features_for = feature_row or _feature_row
    features, targets, times = [], [], []
    for game, known, clocks in _observed_training_cases(history):
        row = features_for(game, known)
        if row is not None:
            features.append(_vector(row))
            targets.append(_targets(game))
            times.append(clocks)
    return np.asarray(features), np.asarray(targets), times


def _fit(x, y, times):
    holdout = max(MIN_HOLDOUT, int(len(x) * 0.24))
    if len(x) <= holdout:
        return None
    # Delayed labels can be interleaved with labels collected on time.
    available_indices = _holdout_fit_indices(times, holdout)
    fit_n = len(available_indices)
    if fit_n < MIN_TRAIN:
        return None
    early = _ridge_fit(x[available_indices], y[available_indices], alpha=ALPHA)
    predicted = _predict(early, x[-holdout:])
    residuals = y[-holdout:] - predicted
    point_errors = _points(y[-holdout:]) - _points(predicted)
    if not np.isfinite(residuals).all() or np.any(np.std(point_errors, axis=0) < 3):
        raise ValueError("insufficient empirical score volatility")
    diagnostics = {
        "holdout_n": holdout,
        "holdout_fit_n": fit_n,
        "holdout_team_mae": round(float(np.abs(point_errors).mean()), 2),
        "holdout_total_mae": round(float(np.abs(point_errors.sum(axis=1)).mean()), 2),
        "holdout_pace_mae": round(float(np.abs(residuals[:, 0]).mean()), 2),
        "holdout_total_bias_pred_minus_actual": round(float(-point_errors.sum(axis=1).mean()), 2),
    }
    return _ridge_fit(x, y, alpha=ALPHA), residuals, diagnostics


def prepare_v803_predictor(games, asof):
    """Reuse a fit across fixtures sharing one verified history and cutoff."""
    return _prepare_predictor(games, asof, VERSION, _feature_row)


def prepare_v803_opponent_predictor(games, asof):
    """Isolated MAP-01B ablation on the same V8.03 evidence and outcomes."""
    return _prepare_predictor(games, asof, OPPONENT_VERSION, opponent_feature_row)


def prepare_v803_strength_predictor(games, asof):
    return _prepare_predictor(games, asof, STRENGTH_VERSION, partial(opponent_feature_row, pace=False))


def prepare_v803_pace_predictor(games, asof):
    return _prepare_predictor(games, asof, PACE_VERSION, partial(opponent_feature_row, strength=False))


def _prepare_predictor(games, asof, version, feature_row):
    cutoff = _time(asof)
    history = _observed_history(games, cutoff)
    historical_ids = {str(game["game_id"]) for game, _ in history}

    @lru_cache(maxsize=2)
    def fitted_history(excluded_game_id):
        evidence = (tuple(row for row in history if str(row[0]["game_id"]) != excluded_game_id)
                    if excluded_game_id is not None else history)
        past = [game for game, _ in evidence]
        x, y, times = _examples(evidence, feature_row)
        return past, len(x), _fit(x, y, times)

    def predict(scheduled_game, n=5000, *, trajectory_sink=None):
        return _predict_fixture(scheduled_game, cutoff, n, historical_ids, fitted_history, version, feature_row,
                                trajectory_sink)

    return predict


def predict_v803(games, scheduled_game, asof, n=5000):
    return prepare_v803_predictor(games, asof)(scheduled_game, n=n)


def _predict_fixture(scheduled_game, cutoff, n, historical_ids, fitted_history, version, feature_row,
                     trajectory_sink):
    if type(n) is not int or not 500 <= n <= 20000:
        raise ValueError("n outside research simulation bounds")
    tip = _time(scheduled_game["start_utc"])
    if tip <= cutoff + LEAD:
        raise ValueError("must capture at least 15 min before tipoff")
    if scheduled_game["home"] == scheduled_game["away"]:
        raise ValueError("same team scheduled twice")
    game_id = str(scheduled_game["game_id"])
    past, training_examples, fit = fitted_history(game_id if game_id in historical_ids else None)
    if fit is None:
        return {"status": "insufficient_evidence", "model_id": version,
                "training_examples": training_examples}
    fresh = feature_row(scheduled_game, past)
    if fresh is None:
        return {"status": "insufficient_team_history", "model_id": version,
                "training_examples": training_examples}
    model, residuals, diagnostics = fit
    center = _predict(model, _vector(fresh))[0]
    mean = _points(center)
    if not np.isfinite(center).all() or not 75 <= center[0] <= 125 or np.any((mean < 70) | (mean > 165)):
        return {"status": "unreliable_extrapolation", "model_id": version}
    # Preserve the V8.03 seed across variants to limit sampling noise in the ablation.
    seed = int.from_bytes(sha256(f"{VERSION}|{scheduled_game['game_id']}|{cutoff.isoformat()}".encode()).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    # Bootstrap pace and two efficiencies together; preserve their dependence.
    # No hard-coded subtraction based on the nine already settled games.
    sampled = center + residuals[rng.integers(len(residuals), size=n)] - residuals.mean(axis=0)
    sampled += rng.multivariate_normal(np.zeros(3), np.cov(residuals, rowvar=False) * .08, size=n)
    sampled[:, 0] = np.clip(sampled[:, 0], 65, 140)
    sampled[:, 1:] = np.clip(sampled[:, 1:], 55, 180)
    regulation = np.clip(np.rint(_points(sampled)), 60, 180).astype(int)
    draws, ties, periods = _resolve_overtime_draws(regulation, mean, rng)
    selected, mass = _scenario(draws)
    home, away = draws.T
    win = float(np.mean(home > away))
    if trajectory_sink is not None:
        trajectory_sink.append((regulation, draws, periods))
    quantiles = lambda v: [round(float(z), 1) for z in np.quantile(v, [.1, .5, .9])]
    return {
        "status": "shadow_only", "model_id": version,
        "evidence_policy": "observed_boxscore_cutoff",
        "game_id": str(scheduled_game["game_id"]),
        "start_utc": tip.isoformat(), "forecast_time_utc": cutoff.isoformat(),
        "home": str(scheduled_game["home"]), "away": str(scheduled_game["away"]),
        "scenario_home": selected[0], "scenario_away": selected[1],
        "scenario_bin_size_pts": 5, "scenario_bin_probability_pct": round(mass * 100, 2),
        "mean_home": round(float(home.mean()), 2), "mean_away": round(float(away.mean()), 2),
        "mean_total": round(float((home + away).mean()), 2),
        "regulation_mean_home": round(float(mean[0]), 2),
        "regulation_mean_away": round(float(mean[1]), 2),
        "expected_possessions": round(float(center[0]), 2),
        "expected_home_points_per_100": round(float(center[1]), 2),
        "expected_away_points_per_100": round(float(center[2]), 2),
        "home_win_probability_pct": round(100 * win, 2),
        "away_win_probability_pct": round(100 * (1 - win), 2),
        "home_p10_p50_p90": quantiles(home), "away_p10_p50_p90": quantiles(away),
        "total_p10_p50_p90": quantiles(home + away),
        "overtime_probability_pct": round(100 * ties / n, 2),
        "overtime_trajectory_count": ties, "overtime_max_periods_simulated": int(periods.max()),
        "final_scores_include_simulated_overtime": True,
        "training_examples": training_examples, "history_matches": len(past),
        "home_sample": fresh["home_sample"], "away_sample": fresh["away_sample"],
        "source": "Observed regulation team boxscores; joint pace and efficiency " + CONTEXT_LABELS[version],
        "uncertainty": "Research only; no verified lineups/injuries; overtime approximation.",
        "n": n, **diagnostics,
    }
