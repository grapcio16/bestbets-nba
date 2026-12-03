"""Pooled team strength and common pace from one already filtered V8 history."""
import numpy as np

from v8_shadow.engine import _feature_row

# Fixed prior for the initial ablation. These strengths are not tuned.
PRIOR_GAMES = 12.0


def _centered_fit(design, target):
    columns = design.mean(axis=0)
    average = target.mean()
    centered = design - columns
    penalties = PRIOR_GAMES * np.eye(design.shape[1])
    weights = np.linalg.solve(centered.T @ centered + penalties,
                              centered.T @ (target - average))
    return weights, average - columns @ weights


def opponent_feature_row(game, past, *, strength=True, pace=True):
    """Append a regularized opponent/pace block to the unchanged V8.03 row."""
    baseline = _feature_row(game, past)
    if baseline is None:
        return None

    teams = sorted({g[side] for g in past for side in ("home", "away")})
    team_index = {team: i for i, team in enumerate(teams)}
    team_count = len(teams)
    home = np.array([team_index[g["home"]] for g in past])
    away = np.array([team_index[g["away"]] for g in past])
    row = np.arange(len(past))
    home_poss = np.array([g["home_poss"] for g in past], dtype=float)
    away_poss = np.array([g["away_poss"] for g in past], dtype=float)
    possessions = (home_poss + away_poss) / 2
    h, a = team_index[game["home"]], team_index[game["away"]]
    context = []
    if strength:
        home_scores = np.array([g["home_score"] for g in past], dtype=float)
        away_scores = np.array([g["away_score"] for g in past], dtype=float)
        # One observation per scoring team, with both opponent and venue in the fit.
        attack = np.zeros((2 * len(past), 2 * team_count + 1))
        attack[row, home] = attack[row, team_count + away] = 1
        attack[row + len(past), away] = attack[row + len(past), team_count + home] = 1
        attack[row, -1], attack[row + len(past), -1] = .5, -.5
        scoring, _ = _centered_fit(attack, np.r_[home_scores / possessions, away_scores / possessions] * 100)
        context.extend([scoring[h], scoring[team_count + a], scoring[a], scoring[team_count + h]])
    if pace:
        pace_design = np.zeros((len(past), team_count))
        pace_design[row, home] = pace_design[row, away] = 1
        pace_effects, neutral_pace = _centered_fit(pace_design, possessions)
        context.append(neutral_pace + pace_effects[h] + pace_effects[a] - baseline["league_pace"])
    return {**baseline, "x": np.r_[baseline["x"], context]}
