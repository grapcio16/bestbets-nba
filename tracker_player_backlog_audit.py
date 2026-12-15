"""Read-only public ESPN evidence audit for historical player settlement.

No database client, credentials, forecast values, DNP writes, or production
side effects. The audit emits only public event/athlete/team identities and
their evidence class. Compare its output with private pending forecast keys
outside the repository; absence never means DNP.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from math import isfinite

import pandas as pd

from espn_player_data import ALIASES, ESPN_SUMMARY, minutes, parse_summary

MAX_AUDIT_GAMES = 250


def _team(obj):
    raw = str((obj or {}).get("abbreviation") or "").upper()
    return ALIASES.get(raw, raw)


def _score(value):
    score = float(value)
    if not isfinite(score) or score != int(score) or not 55 <= score <= 200:
        raise ValueError("invalid final score")
    return int(score)


def _dnp_stats_are_consistent(stats, labels):
    """Allow empty DNP stats, placeholders or explicit zeroes only."""
    if stats is None or stats == []:
        return True
    if not isinstance(stats, list) or not labels or len(stats) != len(labels):
        return False
    for value in stats:
        if value is None:
            continue
        token = str(value).strip().lower()
        if token in {"", "-", "--", "n/a", "0:00", "00:00", "0-0"}:
            continue
        try:
            if float(token) == 0:
                continue
        except (ValueError, TypeError):
            pass
        return False
    return True


def classify_final_player_evidence(payload, game):
    """Match exact event, final score, teams and explicit athlete evidence.

    Contradictory rows, invalid minutes, conflicting teams and incomplete
    statistics are unverified. Missing athletes are not implicitly DNP.
    """
    gid = str(game["game_id"])
    if not gid.isdecimal() or int(game["status_code"]) != 3:
        raise ValueError("expected final")
    header = payload.get("header") or {}
    competitions = header.get("competitions") or []
    if len(competitions) != 1:
        raise ValueError("ambiguous competition")
    match = competitions[0]
    if str(header.get("id") or match.get("id") or "") != gid:
        raise ValueError("event mismatch")
    if match.get("id") and str(match["id"]) != gid:
        raise ValueError("competition mismatch")
    status = (match.get("status") or {}).get("type") or {}
    if not (status.get("completed") is True or
            str(status.get("name") or "").startswith("STATUS_FINAL")):
        raise ValueError("unverified final status")
    if status.get("state") not in (None, "post") or status.get("completed") is False:
        raise ValueError("conflicting final status")
    competitors = match.get("competitors") or []
    sides = {c.get("homeAway"): c for c in competitors}
    if len(competitors) != 2 or set(sides) != {"home", "away"}:
        raise ValueError("ambiguous teams")
    expected = {_team({"abbreviation": game["home"]}), _team({"abbreviation": game["away"]})}
    if len(expected) != 2 or "" in expected or _score(game["home_score"]) == _score(game["away_score"]):
        raise ValueError("invalid matchup")
    for side in ("home", "away"):
        c = sides[side]
        if (_team(c.get("team")) != _team({"abbreviation": game[side]}) or
                _score(c.get("score")) != _score(game[side + "_score"])):
            raise ValueError("team or final score mismatch")

    # Normalize aliases before calling the existing boxscore parser.
    normalized = dict(game, home=_team({"abbreviation": game["home"]}),
                      away=_team({"abbreviation": game["away"]}))
    listed, dnp_flags, non_dnp, contradict = set(), set(), set(), set()
    observed_teams, teams_by_athlete = set(), {}
    blocks = (payload.get("boxscore") or {}).get("players") or []
    if not isinstance(blocks, list):
        raise ValueError("invalid boxscore")
    for block in blocks:
        team = _team(block.get("team"))
        if team not in expected:
            continue
        for group in block.get("statistics") or []:
            athletes = group.get("athletes") or []
            if not isinstance(athletes, list) or not athletes:
                continue
            observed_teams.add(team)
            labels = [str(x).upper() for x in (group.get("labels") or group.get("names") or [])]
            for item in athletes:
                pid = str((item.get("athlete") or {}).get("id") or "")
                if not pid.isdecimal():
                    continue
                identity = (pid, team)
                listed.add(identity)
                teams_by_athlete.setdefault(pid, set()).add(team)
                stats = item.get("stats") or []
                time_played = None
                if isinstance(stats, list) and len(stats) == len(labels):
                    values = dict(zip(labels, stats))
                    time_played = minutes(values.get("MIN") or values.get("MINUTES"))
                if item.get("didNotPlay") is True:
                    dnp_flags.add(identity)
                    if ((time_played is not None and time_played > 0) or
                            not _dnp_stats_are_consistent(item.get("stats"), labels)):
                        contradict.add(identity)
                else:
                    non_dnp.add(identity)

    valid_played = {}
    for row in parse_summary(payload, normalized):
        pid, team = str(row.get("PLAYER_ID") or ""), row.get("TEAM_ABBREVIATION")
        identity = (pid, team)
        if identity not in listed or str(row.get("GAME_ID")) != gid:
            continue
        try:
            mins, pts, reb, ast = (float(row[k]) for k in ("MIN","PTS","REB","AST"))
            if not (all(isfinite(v) for v in (mins,pts,reb,ast)) and
                    0 < mins <= 60 and 0 <= pts <= 100 and 0 <= reb <= 50 and
                    0 <= ast <= 40 and all(v == int(v) for v in (pts,reb,ast))):
                continue
            valid_played.setdefault(identity,set()).add((mins,pts,reb,ast))
        except (ValueError,TypeError,KeyError,OverflowError):
            continue

    ambiguous = (contradict | (dnp_flags & non_dnp) |
                 {(pid,team) for pid,team in listed if len(teams_by_athlete[pid])>1})
    played = {identity for identity, rows in valid_played.items()
              if len(rows) == 1 and identity not in dnp_flags and identity not in ambiguous}
    explicit_dnp = dnp_flags - ambiguous - valid_played.keys()
    return {"game_id": gid, "status": "verified" if observed_teams == expected else "partial",
            "observed_teams": sorted(observed_teams),
            "played": sorted(played), "explicit_dnp": sorted(explicit_dnp),
            "listed_unverified": sorted(listed - played - explicit_dnp)}


def fetch_public_evidence(game):
    """One bounded public data request, never read or write any external DB."""
    from sources import memoized_json

    gid = str(game["game_id"])
    try:
        payload, meta = memoized_json("espn-backlog-audit-"+gid, ESPN_SUMMARY,
            params={"event":gid}, ttl_seconds=100*86400, refresh=True, request_timeout=6)
        if not isinstance(payload,dict) or meta.get("stale") or not meta.get("timestamp"):
            raise ValueError("unverified source")
        report = classify_final_player_evidence(payload, game)
        # Public-only game metadata allows a strict read-only join with pending
        # records offline; this does not expose a private forecast cohort.
        report.update({"start_utc": pd.to_datetime(game["start_utc"], utc=True).isoformat(),
                       "home": str(game["home"]), "away": str(game["away"]),
                       "home_score": int(game["home_score"]), "away_score": int(game["away_score"])})
        return report
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,OSError,
            ConnectionError,TimeoutError,OverflowError,IndexError) as exc:
        # Never assume missing data means DNP, and never leak request details.
        return {"game_id":gid,"status":"unavailable","error_type":type(exc).__name__}


def audit_public_window(season, first_date, last_date, *, max_games=MAX_AUDIT_GAMES):
    """Audit the whole public finals window, not a private forecast cohort."""
    from simulation_sources import historical_espn_results

    first = pd.to_datetime(first_date,utc=True,errors="raise").normalize()
    end = pd.to_datetime(last_date,utc=True,errors="raise").normalize()+pd.Timedelta(days=1)
    if end <= first or end-first > pd.Timedelta(days=32) or not 1<=max_games<=MAX_AUDIT_GAMES:
        raise ValueError("invalid audit window")
    history, notes = historical_espn_results(season, refresh=True, lookback_months=3)
    if notes or history is None or history.empty:
        raise RuntimeError("fresh season finals unavailable")
    starts=pd.to_datetime(history["start_utc"],errors="coerce",utc=True)
    games=history[(starts>=first)&(starts<end)].drop_duplicates("game_id")
    if games.empty or len(games)>max_games:
        raise ValueError("empty or oversized audit window; narrow the public dates")
    print("BACKLOG_AUDIT_WINDOW "+json.dumps({"season":season,"first_date":first_date,
          "last_date":last_date,"games":len(games)},sort_keys=True),flush=True)
    # A small fixed pool, one request per event, no retries/backfill or writes.
    with ThreadPoolExecutor(max_workers=4) as pool:
        for report in pool.map(fetch_public_evidence,games.to_dict("records")):
            print("BACKLOG_AUDIT "+json.dumps(report,sort_keys=True),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season",required=True)
    parser.add_argument("--first-date",required=True)
    parser.add_argument("--last-date",required=True)
    args=parser.parse_args()
    audit_public_window(args.season,args.first_date,args.last_date)


if __name__=="__main__":
    main()
