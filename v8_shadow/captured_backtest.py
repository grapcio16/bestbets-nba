"""Offline comparison of V8 models using captured fixture and boxscore clocks."""
from functools import partial

import numpy as np
import pandas as pd

from v8_shadow.engine import LEAD, _observed_history, predict_v8
from v8_shadow.engine_v803 import (
    OPPONENT_VERSION, PACE_VERSION, STRENGTH_VERSION, VERSION, _targets,
    prepare_v803_opponent_predictor, prepare_v803_pace_predictor,
    prepare_v803_predictor, prepare_v803_strength_predictor,
)
from v8_shadow.evaluation import evaluate_records


def _clock(value):
    stamp = pd.Timestamp(value)
    if pd.isna(stamp) or stamp.tzinfo is None:
        raise ValueError("an explicit timezone is required for capture clocks")
    return stamp.tz_convert("UTC")


def replay_pair(*, cases, boxscores, evaluation_asof, n=5000, opponent_ablation=False):
    """Replay one declared capture per fixture through both V8 engines.

    Each case carries a fixture, its capture time, and the common forecast
    cutoff. Boxscores carry their original collected_utc. Results are offline
    metrics and are never written to the prospective forecast archive. In
    opponent_ablation mode the pair is V8.03 and its opponent/pace variant.
    """
    mode = "captured_opponent_ablation" if opponent_ablation else "captured_replay"
    return _replay(cases, boxscores, evaluation_asof, n, mode)


def replay_opponent_components(*, cases, boxscores, evaluation_asof, n=5000):
    """Score V8.03, strength, pace and both together on one common cohort."""
    return _replay(cases, boxscores, evaluation_asof, n, "captured_component_ablation")


def _replay(cases, boxscores, evaluation_asof, n, mode):
    components = mode == "captured_component_ablation"
    v802_baseline = mode == "captured_replay"
    versions = (VERSION, OPPONENT_VERSION, STRENGTH_VERSION, PACE_VERSION)
    if v802_baseline:
        factories = (prepare_v803_predictor,)
    else:
        factories = (prepare_v803_predictor, prepare_v803_opponent_predictor)
        if components:
            factories += (prepare_v803_strength_predictor, prepare_v803_pace_predictor)
    evaluation_clock = _clock(evaluation_asof)
    if type(n) is not int or not 500 <= n <= 20000:
        raise ValueError("n outside research simulation bounds")
    declared = {}
    for case in cases:
        fixture = case["fixture"]
        game_id = str(fixture["game_id"])
        if not game_id.isdecimal() or fixture["home"] == fixture["away"]:
            raise ValueError("invalid fixture identity")
        if game_id in declared:
            raise ValueError("one predeclared capture per fixture is required")
        tip, clock, captured = (_clock(stamp) for stamp in
                                (fixture["start_utc"], case["asof"], case["captured_at"]))
        if not (captured <= clock < tip - LEAD and clock <= evaluation_clock):
            raise ValueError("invalid pregame capture timing")
        declared[game_id] = (clock, {"game_id": game_id, "start_utc": tip,
                                    "home": fixture["home"], "away": fixture["away"]})

    observed = _observed_history(boxscores, evaluation_clock)
    finals = {str(game["game_id"]): (game, available) for game, available in observed}
    records = []
    coverage = []
    component_errors = {version: [] for version in versions} if components else {}
    previous_clock = None
    for game_id, (clock, fixture) in sorted(declared.items(), key=lambda item: item[1][0]):
        if clock != previous_clock:
            evidence = tuple(row for row, available in observed if available <= clock)
            engines = tuple(prepare(evidence, clock) for prepare in factories)
            previous_clock = clock
        past = tuple(row for row in evidence if row["game_id"] != game_id)
        # The prepared candidate excludes any prior result with this fixture ID.
        fixture_engines = engines
        if v802_baseline:
            fixture_engines = (partial(predict_v8, past, asof=clock, respect_collection_time=True), *engines)
        predictions = []
        for engine in fixture_engines:
            try:
                predictions.append(engine(fixture, n=n))
            except ValueError:
                predictions.append({"status": "model_rejected_evidence"})
        actual, settled = finals.get(game_id, (None, None))
        final_status = "final_unavailable_at_evaluation"
        if actual is not None:
            matches = (all(actual[side] == fixture[side] for side in ("home", "away"))
                       and _clock(actual["start_utc"]) == fixture["start_utc"]
                       and float(actual["home_score"]) != float(actual["away_score"]))
            final_status = "verified_final" if matches else "final_identity_or_score_mismatch"

        status = [p["status"] for p in predictions]
        row = {"game_id": game_id, "asof": clock.isoformat(), "history_games": len(past),
               "baseline_status": status[0], "candidate_status": status[1],
               "baseline_training_examples": predictions[0].get("training_examples"),
               "candidate_training_examples": predictions[1].get("training_examples"),
               "final_status": final_status}
        if components:
            row["models"] = {version: {"status": p["status"], "training_examples": p.get("training_examples")}
                             for version, p in zip(versions, predictions)}
        coverage.append(row)
        if any(state != "shadow_only" for state in status):
            row["settlement"] = "missing_common_forecast" if components else "missing_paired_forecast"
            continue
        if final_status != "verified_final":
            row["settlement"] = final_status
            continue
        row["settlement"] = "common_final" if components else "paired_final"
        if components:
            observed_targets = _targets(actual)
        for prediction in predictions:
            if components:
                predicted_targets = np.array([prediction["expected_possessions"],
                                              prediction["expected_home_points_per_100"],
                                              prediction["expected_away_points_per_100"]])
                component_errors[prediction["model_id"]].append(np.abs(predicted_targets - observed_targets))
            records.append({**prediction, **fixture, "issued_at": clock, "settled_at": settled,
                            "actual_home": actual["home_score"], "actual_away": actual["away_score"],
                            "home_win_pct": prediction["home_win_probability_pct"], "report": prediction})

    scorecard = evaluate_records(records, [], asof=evaluation_clock)
    comparisons = scorecard["common_game_comparisons"]
    result = {"mode": mode, "evaluation_asof": evaluation_clock.isoformat(),
              "cases_n": len(declared), "coverage": coverage,
              "limitation": "Replay requires independently verified captures. It is separate from prospective evaluation."}
    if components:
        model_metrics = scorecard["model_metrics"]
        for version, errors in component_errors.items():
            if errors and version in model_metrics:
                pace_mae, home_efficiency_mae, away_efficiency_mae = np.mean(errors, axis=0)
                model_metrics[version].update(pace_mae=round(float(pace_mae), 3),
                                              home_efficiency_mae=round(float(home_efficiency_mae), 3),
                                              away_efficiency_mae=round(float(away_efficiency_mae), 3))
        return {**result, "common_n": sum(row["settlement"] == "common_final" for row in coverage),
                "models": list(versions), "model_metrics": model_metrics, "comparisons": comparisons}
    return {**result, "comparison": comparisons[0] if comparisons else None}
