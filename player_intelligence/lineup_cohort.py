"""Read-only evaluation of declared, prospective lineup forecasts."""
from collections import Counter, defaultdict
from datetime import timedelta
import re

import pandas as pd

from player_intelligence.evaluation import METRICS, evaluate_paired
from player_intelligence.lineup_scenarios import EMPIRICAL_MODEL_ID, MODEL_ID
from player_intelligence.nba_boxscore import TEAMS, _game_id, _player_id, utc
from player_intelligence.pregame_snapshot import snapshot_digest
from player_intelligence.research_archive import lineup_forecast_envelope
from player_intelligence.rotation import LEAD


MODELS = (MODEL_ID, EMPIRICAL_MODEL_ID)


def _variant(assumptions):
    if set(assumptions) - {"active_ids", "out_ids"}:
        raise ValueError("unexpected lineup scenario assumptions")
    result = {}
    for key in ("active_ids", "out_ids"):
        ids = tuple(assumptions.get(key, ()))
        if any(not isinstance(pid, str) or not pid.startswith("nba:")
               or _player_id(pid[4:]) != pid for pid in ids):
            raise ValueError("canonical NBA player IDs required")
        result[key] = sorted(set(ids))
    if set(result["active_ids"]) & set(result["out_ids"]):
        raise ValueError("conflicting scenario assumptions")
    return result


def _case_key(game, cutoff, assumptions):
    gid = game["game_id"]
    if not isinstance(gid, str) or not gid.startswith("nba:"):
        raise ValueError("canonical NBA fixture required")
    _game_id(gid[4:])
    home, away = game["home"], game["away"]
    if home not in TEAMS or away not in TEAMS or home == away:
        raise ValueError("distinct NBA teams required")
    tip, cutoff = utc(game["start_utc"]), utc(cutoff)
    if not cutoff < tip - LEAD:
        raise ValueError("cutoff outside pregame window")
    return gid, home, away, tip.isoformat(), cutoff.isoformat(), snapshot_digest(_variant(assumptions))


def declare_lineup_case(*, game, cutoff_utc, assumptions, schedule_evidence_ref, clock=None):
    """Capture the intended case before its cutoff and before reading any final.

    The schedule evidence reference should come from the verified pregame feed.
    The returned digest binds the declaration fields, not the trust of that feed.
    """
    gid, home, away, tip, cutoff, _ = _case_key(game, cutoff_utc, assumptions)
    declared = utc(clock() if clock is not None else pd.Timestamp.now(tz="UTC"))
    if not declared <= utc(cutoff):
        raise ValueError("lineup case must be declared before the cutoff")
    if not isinstance(schedule_evidence_ref, str) or not schedule_evidence_ref.strip():
        raise ValueError("verified schedule evidence reference required")
    result = {"game": {"game_id": gid, "home": home, "away": away, "start_utc": tip},
              "cutoff_utc": cutoff, "declared_at": declared.isoformat(),
              "schedule_evidence_ref": schedule_evidence_ref, "assumptions": _variant(assumptions),
              "model_ids": list(MODELS)}
    return {**result, "declaration_sha256": snapshot_digest(result)}


def _declared_key(case):
    verified = declare_lineup_case(game=case["game"], cutoff_utc=case["cutoff_utc"],
                                   assumptions=case["assumptions"], schedule_evidence_ref=case["schedule_evidence_ref"],
                                   clock=lambda: case["declared_at"])
    if verified != case:
        raise ValueError("lineup declaration integrity mismatch")
    return _case_key(case["game"], case["cutoff_utc"], case["assumptions"])


def _paired_records(plans, case):
    """Adapt both published rotation formats to the existing paired evaluator."""
    game = case["game"]
    for record in plans.values():
        plan = record["plan"]
        model = plan["model_id"]
        for team, rotation in plan["teams"].items():
            active = rotation["active_players"] if model == MODEL_ID else rotation["empirical"]["players"]
            players = [{"player_id": row["player_id"], **{key: row[key] for key in METRICS}} for row in active]
            for row in rotation["excluded_players"]:
                if row["availability"] not in ("out", "assumed_out"):
                    raise ValueError("invalid exclusion in sealed lineup plan")
                players.append({"player_id": row["player_id"], **dict.fromkeys(METRICS, 0)})
            yield {"evidence_mode": "prospective", "start_utc": game["start_utc"], "issued_at": record["issued_at"],
                   "scenario_id": case["declaration_sha256"], "snapshot_sha256": plan["snapshot_sha256"],
                   "history_sha256": plan["comparison_sha256"], "projection": {
                       "status": plan["status"], "game_id": game["game_id"], "team": team,
                       "model_id": model, "asof": plan["asof"], "players": players,
                   }}


def evaluate_lineup_cohort(*, declarations, forecasts, actuals, asof):
    """Expose coverage and scores per declared case with no postgame branch choice."""
    evaluated_at = utc(asof)
    declared = {}
    for case in declarations:
        key = _declared_key(case)
        if key in declared:
            raise ValueError("duplicate lineup case declaration")
        if utc(case["declared_at"]) > evaluated_at:
            raise ValueError("lineup declaration not yet observed")
        declared[key] = case

    grouped = defaultdict(dict)
    undeclared = set()
    for record in forecasts:
        if record.get("evidence_mode") != "prospective":
            raise ValueError("only prospective lineups belong in this cohort")
        if utc(record["issued_at"]) > evaluated_at:
            continue
        plan = record["plan"]
        verified = lineup_forecast_envelope(plan, issued_at=record["issued_at"])
        if verified != record:
            raise ValueError("lineup forecast integrity mismatch")
        key = _case_key(plan["game"], plan["asof"], plan["assumptions"])
        model = plan["model_id"]
        if key not in declared:
            undeclared.add((key, model))
            continue
        old = grouped[key].get(model)
        if old is not None and old != record:
            raise ValueError("conflicting immutable forecast for a declared variant")
        grouped[key][model] = record

    wanted_games = {key[0] for key in declared}
    finals = defaultdict(list)
    final_tips = {}
    for row in actuals:
        gid = row.get("game_id")
        if gid not in wanted_games or row.get("final_verified") is not True or row.get("regulation_only") is not True:
            continue
        tip, seen = utc(row["start_utc"]), utc(row["observed_at"])
        if not tip + timedelta(hours=4) <= seen <= evaluated_at:
            continue
        if final_tips.setdefault(gid, tip) != tip:
            raise ValueError("one NBA game ID has conflicting verified final tipoffs")
        finals[(gid, tip.isoformat())].append(row)
    results = []
    scored_games = set()
    fully_paired_games = set()
    for key, case in sorted(declared.items()):
        forecasts_by_model = grouped.get(key, {})
        missing = sorted(set(case["model_ids"]) - set(forecasts_by_model))
        result = {"declaration": case, "missing_models": missing, "metrics": None, "fully_paired": False}
        hashes = [entry["plan"].get("comparison_sha256") for entry in forecasts_by_model.values()]
        if utc(case["cutoff_utc"]) > evaluated_at:
            result["status"] = "pending_cutoff"
        elif missing:
            result["status"] = "missing_forecast"
        elif any(not re.fullmatch(r"[0-9a-f]{64}", str(h)) for h in hashes) or len(set(hashes)) != 1:
            result["status"] = "evidence_mismatch"
        else:
            actual_rows = [row for row in finals.get((key[0], key[3]), ()) if row["team"] in (key[1], key[2])]
            metrics = evaluate_paired(forecasts=_paired_records(forecasts_by_model, case), actuals=actual_rows,
                                      models=case["model_ids"], asof=evaluated_at)
            result.update(status=metrics["status"], metrics=metrics, comparison_sha256=hashes[0])
            if metrics["paired_players"]:
                scored_games.add(key[0])
            active_truth = {(row["team"], row["player_id"]) for row in actual_rows if row.get("played") is True}
            first_plan = forecasts_by_model[MODEL_ID]["plan"]
            expected = {(team, player["player_id"]) for team, rotation in first_plan["teams"].items()
                        for player in (*rotation["active_players"], *rotation["excluded_players"])}
            result["unforecast_actual_players"] = len(active_truth - expected)
            if (metrics["paired_team_games"] == 2 and not metrics["unmatched_players"]
                    and not metrics["missing_actual_players"] and not result["unforecast_actual_players"]):
                result["fully_paired"] = True
                fully_paired_games.add(key[0])
        results.append(result)
    return {"asof": evaluated_at.isoformat(), "declared_cases": len(declared), "distinct_scored_games": len(scored_games),
            "distinct_fully_paired_games": len(fully_paired_games),
            "unlisted_forecasts": len(undeclared), "coverage": dict(Counter(row["status"] for row in results)),
            "cases": results}
