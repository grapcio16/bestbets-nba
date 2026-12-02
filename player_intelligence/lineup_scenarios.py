"""Research rotation inputs built from one sealed pregame snapshot."""
from __future__ import annotations

from collections import defaultdict

from player_intelligence.empirical import complete_history, rotation_history_digest, simulate_players
from player_intelligence.nba_boxscore import _player_id, utc
from player_intelligence.pregame_snapshot import _match, _ref, _source_times, snapshot_digest
from player_intelligence.rotation import (
    GTD_STATUSES, LEAD, MAX_PLAYER_MINUTES, MAX_STATUS_AGE, OVERTIME_MINUTES, project_rotation,
)

MODEL_ID = "player_intelligence_lineup_shadow_v01"
EMPIRICAL_MODEL_ID = "player_intelligence_lineup_empirical_shadow_v01"
SCENARIO_FIELDS = ("game", "asof", "snapshot_sha256", "lineup_evidence_sha256", "draws",
                   "model_id", "assumptions", "evidence_sha256")
ON_COURT = 5


def _sealed(snapshot):
    manifest = {key: value for key, value in snapshot.items() if key != "snapshot_sha256"}
    if snapshot.get("snapshot_sha256") != snapshot_digest(manifest):
        raise ValueError("snapshot fingerprint mismatch")
    cutoff = utc(snapshot["asof"])
    if cutoff + LEAD >= utc(snapshot["game"]["start_utc"]):
        raise ValueError("pregame cutoff expired")
    return cutoff


def _lineup_evidence(game, cutoff, rosters, records):
    """Use the latest fresh release per kind. Confirmation takes precedence."""
    evidence = defaultdict(list)
    for record in records:
        team = record.get("team")
        if team not in rosters or record.get("game_id") != game["game_id"] or record.get("verified") is not True:
            continue
        times = _source_times(record, cutoff)
        if times is None:
            continue
        published, captured = times
        if not _match(record, game):
            raise ValueError("lineup fixture identity mismatch")
        if published < cutoff - MAX_STATUS_AGE:
            continue
        kind = record.get("kind")
        if kind not in ("confirmed", "projected"):
            raise ValueError("unsupported lineup kind")
        eligible = {p["player_id"] for p in rosters[team]["players"]}
        starters = sorted(_player_id(pid) for pid in record["nba_person_ids"])
        if len(set(starters)) != ON_COURT or len(starters) != ON_COURT or not set(starters) <= eligible:
            raise ValueError("lineup must contain five distinct players on the verified roster")
        evidence[team].append((kind, published, captured, tuple(starters), _ref(record)))

    result = {}
    for team in rosters:
        candidates = evidence[team]
        if not candidates:
            result[team] = {"status": "unknown", "starter_ids": []}
            continue
        kind = "confirmed" if any(row[0] == "confirmed" for row in candidates) else "projected"
        published = max(row[1] for row in candidates if row[0] == kind)
        release = [row for row in candidates if row[:2] == (kind, published)]
        if len({row[3] for row in release}) != 1:
            raise ValueError("conflicting same-publication lineups")
        _, _, captured, starters, ref = max(release, key=lambda row: (row[2], row[4]))
        result[team] = {"status": kind, "starter_ids": list(starters), "evidence_ref": ref,
                        "published_at": published.isoformat(), "captured_at": captured.isoformat()}
    return result


def _scenario_assumptions(rosters, assume_active_ids, assume_out_ids):
    active, out = set(assume_active_ids), set(assume_out_ids)
    roster_ids = {player["player_id"] for roster in rosters.values() for player in roster["players"]}
    if active & out or not (active | out) <= roster_ids:
        raise ValueError("conflicting or unknown scenario assumption")
    return active, out


def _minute_means(team):
    if "empirical" in team:
        return {p["player_id"]: p["minutes"]["mean"] for p in team["empirical"]["players"]}
    return {p["player_id"]: p["minutes"] for p in team["active_players"]}


def build_rotation_plan(*, snapshot, logs, lineups=(), assume_active_ids=(), assume_out_ids=(), n=None):
    """Return both teams' conditional rotations, or an explicit blocked state.

    Regulation includes conditional player markets. Overtime is a minutes-only
    plan for one possible period. Supplying n also runs the empirical adapter
    and requires its observed rotation coverage.
    """
    cutoff = _sealed(snapshot)
    game, rosters = dict(snapshot["game"]), snapshot["rosters"]
    reports = {team: value["report_state"] for team, value in snapshot["diagnostics"].items()}
    active_assumption, out_assumption = _scenario_assumptions(rosters, assume_active_ids, assume_out_ids)
    lineup = _lineup_evidence(game, cutoff, rosters, lineups)
    manifest = {"game": game, "asof": snapshot["asof"], "snapshot_sha256": snapshot["snapshot_sha256"],
                "lineup_evidence_sha256": snapshot_digest(lineup), "draws": n,
                "model_id": MODEL_ID if n is None else EMPIRICAL_MODEL_ID,
                "assumptions": {"active_ids": sorted(active_assumption), "out_ids": sorted(out_assumption)}}
    base = {**manifest, "report_states": reports}
    if any(state != "submitted" for state in reports.values()):
        return {**base, "status": "unverified_injury_report"}

    logs = tuple(logs)
    teams, blockers, history, comparison_history = {}, {}, {}, {}
    for team, roster in rosters.items():
        ids = {p["player_id"] for p in roster["players"]}
        args = dict(game=game, team=team, asof=cutoff, roster=roster, logs=logs,
                    availability=snapshot["availability"], assume_active_ids=ids & active_assumption,
                    assume_out_ids=ids & out_assumption)
        rotation = project_rotation(**args, include_evidence=True)
        if rotation["status"] != "shadow_conditional":
            blockers[team] = rotation
            continue
        active = [p for p in rotation["players"] if p["minutes"] > 0]
        if len(active) <= ON_COURT:
            blockers[team] = {"status": "insufficient_rotation_depth", "eligible_players": len(active)}
            continue
        eligible_ids = {p["player_id"] for p in active}
        team_lineup = lineup[team]
        vacated = set(team_lineup["starter_ids"]) - eligible_ids
        if team_lineup["status"] == "confirmed" and vacated:
            blockers[team] = {"status": "confirmed_lineup_conflict", "player_ids": sorted(vacated)}
            continue
        if vacated:
            team_lineup = {**team_lineup, "status": "projected_incomplete",
                           "starter_ids": sorted(set(team_lineup["starter_ids"]) - vacated),
                           "vacated_starter_ids": sorted(vacated)}
        history[team] = {"player_history": rotation["history_sha256"]}
        distributions = None
        if n is not None:
            empirical = simulate_players(**args, n=n, include_overtime_evidence=True)
            if empirical["status"] != "shadow_conditional":
                blockers[team] = {key: value for key, value in empirical.items() if key != "baseline"}
                continue
            history[team]["complete_rotation_history"] = empirical["complete_history_sha256"]
            distributions = {
                "players": [p for p in empirical["players"] if p["player_id"] in eligible_ids],
                "comparable_games": empirical["comparable_games"],
                "same_absence_games": empirical["same_absence_games"],
                "same_absence_used": empirical["same_absence_used"],
            }
            complete_digest = empirical["complete_history_sha256"]
        else:
            try:
                complete_digest = rotation_history_digest(complete_history(logs, team=team, asof=cutoff,
                                                                           exclude_game_id=game["game_id"]))
            except (KeyError, TypeError, ValueError):
                # This additional history is required for pairing, not for the point plan.
                complete_digest = None
        comparison_history[team] = {**history[team], "complete_rotation_history": complete_digest}
        teams[team] = {
            "lineup": team_lineup, "regulation_team_minutes": rotation["team_minutes"],
            "overtime_team_minutes_per_period": ON_COURT * OVERTIME_MINUTES,
            "active_players": [{**player, "overtime_minutes_per_period":
                                player["minutes"] * OVERTIME_MINUTES / MAX_PLAYER_MINUTES} for player in active],
            "excluded_players": [{"player_id": p["player_id"], "availability": p["availability"]}
                                 for p in rotation["players"] if p["minutes"] == 0],
        }
        if distributions is not None:
            teams[team]["empirical"] = distributions

    if blockers:
        return {**base, "status": "rotation_blocked", "blockers": blockers}
    evidence = {"snapshot_sha256": snapshot["snapshot_sha256"], "lineup_sha256": manifest["lineup_evidence_sha256"],
                "history_sha256_by_team": history}
    manifest["evidence_sha256"] = snapshot_digest(evidence)
    scenario = {key: manifest[key] for key in SCENARIO_FIELDS}
    comparison = (snapshot_digest({**evidence, "history_sha256_by_team": comparison_history})
                  if all(row["complete_rotation_history"] is not None for row in comparison_history.values()) else None)
    plan = {**base, **manifest, "scenario_sha256": snapshot_digest(scenario), "comparison_sha256": comparison,
            "status": "shadow_conditional", "teams": teams}
    return {**plan, "plan_sha256": snapshot_digest(plan)}


def compare_gtd(*, snapshot, logs, player_id, lineups=(), assume_active_ids=(), assume_out_ids=(), n=None):
    """Named IN/OUT branches with common evidence and no probability weights."""
    _sealed(snapshot)
    status = next((row for row in snapshot["availability"] if row["player_id"] == player_id), None)
    if status is None or status["status"] not in GTD_STATUSES:
        raise ValueError("explicit pregame GTD status required")
    active, out = set(assume_active_ids), set(assume_out_ids)
    if player_id in active | out:
        raise ValueError("GTD player already assigned by scenario")
    logs, lineups = tuple(logs), tuple(lineups)
    scenarios = {
        "plays": build_rotation_plan(snapshot=snapshot, logs=logs, lineups=lineups,
                                     assume_active_ids=active | {player_id}, assume_out_ids=out, n=n),
        "sits": build_rotation_plan(snapshot=snapshot, logs=logs, lineups=lineups,
                                    assume_active_ids=active, assume_out_ids=out | {player_id}, n=n),
    }
    result = {"player_id": player_id, "team": status["team"], "reported_status": status["status"],
              "scenarios": scenarios}
    if any(case["status"] != "shadow_conditional" for case in scenarios.values()):
        return {**result, "status": "comparison_blocked"}
    plays, sits = scenarios["plays"], scenarios["sits"]
    if plays["evidence_sha256"] != sits["evidence_sha256"]:
        raise ValueError("GTD comparison requires identical pregame evidence")
    team = status["team"]
    before = _minute_means(plays["teams"][team])
    after = _minute_means(sits["teams"][team])
    changes = {pid: minutes - before[pid] for pid, minutes in after.items()}
    shifts = [{"player_id": pid, "minutes_delta": delta} for pid, delta in changes.items() if delta > 1e-7]
    return {**result, "status": "shadow_conditional", "evidence_sha256": plays["evidence_sha256"],
            "removed_regulation_minutes": before[player_id], "replacement_minutes": shifts,
            "net_reallocated_regulation_minutes": sum(changes.values())}
