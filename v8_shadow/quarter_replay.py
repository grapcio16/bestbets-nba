"""Offline quarter allocations from one V8.02 or V8.03 forecast."""

from simulation_quarter_shadow import N_DRAWS, _aware_utc, replay_regulation_quarters
from v8_shadow.engine import VERSION as V802, predict_v8
from v8_shadow.engine_v803 import VERSION as V803, prepare_v803_predictor


def replay_v8_quarters(*, model_id, games, quarter_history, fixture, asof):
    """Share one fixture and cutoff across the parent and quarter evidence.

    Both team boxscores and quarter history retain their original receipt
    clocks. No forecast is archived by this adapter.
    """
    cutoff = _aware_utc(asof)
    tip = _aware_utc(fixture.get("start_utc"))
    if model_id not in (V802, V803) or not cutoff < tip:
        raise ValueError("a supported V8 parent and timezone-aware pregame cutoff are required")

    trajectories = []
    if model_id == V802:
        parent = predict_v8(games, fixture, cutoff, n=N_DRAWS, respect_collection_time=True,
                            trajectory_sink=trajectories)
    else:
        predict = prepare_v803_predictor(games, cutoff)
        parent = predict(fixture, n=N_DRAWS, trajectory_sink=trajectories)
    if parent["status"] != "shadow_only":
        return {"status": "parent_unavailable", "parent": parent}

    (regulation, final, periods), = trajectories
    quarters = replay_regulation_quarters(quarter_history, fixture, cutoff_utc=cutoff,
                                          base_model_id=model_id, regulation_draws=regulation, final_draws=final)
    if quarters is None:
        return {"status": "quarter_evidence_unavailable", "parent": parent}
    return {"status": "shadow_only", "parent": parent, "quarters": quarters,
            "final_draws": final, "overtime_periods": periods}
