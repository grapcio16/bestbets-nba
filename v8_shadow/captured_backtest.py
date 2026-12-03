"""Offline comparison of V8 models using captured fixture and boxscore clocks."""
from functools import partial

import pandas as pd

from v8_shadow.engine import LEAD, _observed_history, predict_v8
from v8_shadow.engine_v803 import prepare_v803_opponent_predictor, prepare_v803_predictor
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
    previous_clock = None
    for game_id, (clock, fixture) in sorted(declared.items(), key=lambda item: item[1][0]):
        if clock != previous_clock:
            evidence = tuple(row for row, available in observed if available <= clock)
            if opponent_ablation:
                prepared_baseline = prepare_v803_predictor(evidence, clock)
                candidate = prepare_v803_opponent_predictor(evidence, clock)
            else:
                candidate = prepare_v803_predictor(evidence, clock)
            previous_clock = clock
        past = tuple(row for row in evidence if row["game_id"] != game_id)
        # The prepared candidate excludes any prior result with this fixture ID.
        baseline = (prepared_baseline if opponent_ablation else
                    partial(predict_v8, past, asof=clock, respect_collection_time=True))
        predictions = []
        for engine in (baseline, candidate):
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
        coverage.append(row)
        if status != ["shadow_only", "shadow_only"]:
            row["settlement"] = "missing_paired_forecast"
            continue
        if final_status != "verified_final":
            row["settlement"] = final_status
            continue
        row["settlement"] = "paired_final"
        for prediction in predictions:
            records.append({**prediction, **fixture, "issued_at": clock, "settled_at": settled,
                            "actual_home": actual["home_score"], "actual_away": actual["away_score"],
                            "home_win_pct": prediction["home_win_probability_pct"], "report": prediction})

    comparisons = evaluate_records(records, [], asof=evaluation_clock)["common_game_comparisons"]
    return {"mode": "captured_opponent_ablation" if opponent_ablation else "captured_replay",
            "evaluation_asof": evaluation_clock.isoformat(),
            "cases_n": len(declared), "coverage": coverage,
            "comparison": comparisons[0] if comparisons else None,
            "limitation": "Replay requires independently verified captures. It is separate from prospective evaluation."}
