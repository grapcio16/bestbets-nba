"""Opt-in bounded player settlement. No changes to frozen forecasts or model IDs.

Retry metadata is separate from forecast values. Only explicit final ESPN
didNotPlay evidence may exclude an unresolved athlete from future retries.
"""
from __future__ import annotations

import json
import sys
from datetime import timedelta

import pandas as pd

MAX_GAMES = 12
MAX_ATTEMPTS = 5
BACKOFF_HOURS = (2, 6, 24, 72)

RETRY_DDL = (
    """CREATE TABLE IF NOT EXISTS hoopzaro_player_settlement_retry_v1 (
        game_id TEXT PRIMARY KEY,
        attempts INTEGER NOT NULL CHECK (attempts BETWEEN 1 AND 5),
        state TEXT NOT NULL CHECK (state IN
            ('RETRY_REQUIRED','DATA_UNAVAILABLE','REVIEW_REQUIRED','RESOLVED')),
        last_checked_at TIMESTAMPTZ NOT NULL,
        next_retry_at TIMESTAMPTZ,
        reason TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS hoopzaro_player_dnp_evidence_v1 (
        game_id TEXT NOT NULL,
        player_id TEXT NOT NULL,
        team TEXT NOT NULL,
        observed_at TIMESTAMPTZ NOT NULL,
        source TEXT NOT NULL,
        PRIMARY KEY (game_id,player_id,team)
    )""",
)

PENDING_SQL = """
    SELECT DISTINCT p.game_id,p.player_id,p.team,p.start_utc,
        COALESCE(r.attempts,0),r.state,r.next_retry_at,r.last_checked_at
    FROM bestbets_player_forecasts p
    LEFT JOIN hoopzaro_player_settlement_retry_v1 r ON r.game_id=p.game_id
    LEFT JOIN hoopzaro_player_dnp_evidence_v1 d
        ON d.game_id=p.game_id AND d.player_id=p.player_id AND d.team=p.team
    WHERE p.pts_actual IS NULL AND p.forecast_time_utc < p.start_utc
      AND p.start_utc <= %s AND d.game_id IS NULL
      AND p.game_id=ANY(%s)
"""


def pick_due_games(games, now, limit=MAX_GAMES):
    """Two lanes: newest games and oldest overdue work, with no duplicates."""
    if not 1 <= limit <= MAX_GAMES:
        raise ValueError("invalid retry batch size")
    due = [g for g in games if g["state"] != "REVIEW_REQUIRED"
           and (g["next_retry_at"] is None or g["next_retry_at"] <= now)]
    recent = sorted(due, key=lambda g: (g["start_utc"], g["game_id"]), reverse=True)
    backlog = sorted(due, key=lambda g: (
        g["last_checked_at"] or g["start_utc"], g["start_utc"], g["game_id"]))
    chosen = recent[:(2 * limit + 2) // 3]
    used = {g["game_id"] for g in chosen}
    for g in backlog:
        if len(chosen) >= limit:
            break
        if g["game_id"] not in used:
            chosen.append(g)
            used.add(g["game_id"])
    return chosen


def next_retry(attempts, now, missing, verified):
    """Return state and next eligible instant, without treating missing as DNP."""
    if not missing:
        return "RESOLVED", None
    if attempts >= MAX_ATTEMPTS:
        return "REVIEW_REQUIRED", None
    return ("DATA_UNAVAILABLE" if verified else "RETRY_REQUIRED",
            now + timedelta(hours=BACKOFF_HOURS[attempts-1]))


def final_player_evidence(payload, game):
    """Require a matching, completed ESPN header and matching final team scores."""
    from espn_player_data import ALIASES, minutes, parse_summary

    gid = str(game["game_id"])
    if int(game["status_code"]) != 3:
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
    if status.get("state") not in (None, "post"):
        raise ValueError("conflicting final status")

    def code(obj):
        raw = str((obj or {}).get("abbreviation") or "").upper()
        return ALIASES.get(raw, raw)

    competitors = match.get("competitors") or []
    sides = {c.get("homeAway"): c for c in competitors}
    if len(competitors) != 2 or set(sides) != {"home", "away"}:
        raise ValueError("ambiguous teams")
    for side in ("home", "away"):
        c = sides[side]
        if (code(c.get("team")) != str(game[side]) or
                int(str(c.get("score"))) != int(game[side + "_score"])):
            raise ValueError("team or final score mismatch")

    rows = parse_summary(payload, game)
    played = {(str(r["PLAYER_ID"]), str(r["TEAM_ABBREVIATION"])) for r in rows}
    explicit_dnp, conflicting = set(), set(played)
    identities_by_player = {}
    for block in (payload.get("boxscore") or {}).get("players", []):
        team = code(block.get("team"))
        if team not in (str(game["home"]), str(game["away"])):
            continue
        for group in block.get("statistics", []):
            for item in group.get("athletes", []):
                pid = str((item.get("athlete") or {}).get("id") or "")
                if not pid.isdecimal():
                    continue
                identity = (pid, team)
                identities_by_player.setdefault(pid, set()).add(team)
                # Reject an internally contradictory DNP row with positive minutes.
                labels = [str(x).upper() for x in
                          (group.get("labels") or group.get("names") or [])]
                stats = item.get("stats") or []
                time_played = None
                if isinstance(stats, list) and len(stats) == len(labels):
                    values = dict(zip(labels, stats))
                    time_played = minutes(values.get("MIN") or values.get("MINUTES"))
                if item.get("didNotPlay") is True and not (
                        time_played is not None and time_played > 0):
                    explicit_dnp.add(identity)
                else:
                    conflicting.add(identity)
    dnp = {identity for identity in explicit_dnp - conflicting
           if len(identities_by_player[identity[0]]) == 1}
    return rows, dnp


def fetch_final_evidence(game):
    """Refresh this bounded queue only; reject stale fallback or mismatched data."""
    from espn_player_data import ESPN_SUMMARY
    from sources import memoized_json

    gid = str(game["game_id"])
    payload, meta = memoized_json("espn-final-summary-" + gid, ESPN_SUMMARY,
        params={"event": gid}, ttl_seconds=100*86400, refresh=True, request_timeout=6)
    if not isinstance(payload, dict) or meta.get("stale") or not meta.get("timestamp"):
        raise ValueError("unverified source")
    return final_player_evidence(payload, game)


def _pending(conn, now, gids):
    games = {}
    for gid, pid, team, start, attempts, state, due, checked in conn.execute(
            PENDING_SQL, (now, list(gids))).fetchall():
        gid = str(gid)
        entry = games.setdefault(gid, {
            "game_id": gid, "start_utc": start, "attempts": int(attempts),
            "state": state, "next_retry_at": due, "last_checked_at": checked,
            "identities": set(),
        })
        entry["identities"].add((str(pid), str(team)))
    return games


def settle_players_bounded(url, completed, *, fetch_evidence=None, now=None,
                           max_games=MAX_GAMES):
    """Opt-in worker: at most 12 final game requests and durable retry state.

    Existing settlement still validates each played athlete and only updates
    unresolved rows. Sidecar metadata is written only after that operation.
    """
    from tracker_postgres import connect, remote_settle_players

    if completed is None or completed.empty:
        return 0
    fixed_clock = now is not None
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.to_datetime(now, utc=True)
    if pd.isna(now):
        raise ValueError("invalid clock")
    finals = {}
    for game in completed.to_dict("records"):
        try:
            gid = str(game["game_id"])
            if (gid.isdecimal() and len(gid) <= 20 and int(game["status_code"]) == 3
                    and pd.to_datetime(game["start_utc"], utc=True) <= now
                    and 55 <= int(game["home_score"]) <= 200
                    and 55 <= int(game["away_score"]) <= 200
                    and int(game["home_score"]) != int(game["away_score"])):
                finals[gid] = game
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    if not finals:
        return 0
    with connect(url) as conn:
        for ddl in RETRY_DDL:
            conn.execute(ddl)
        conn.commit()
        pending = _pending(conn, now, finals)
    batch = pick_due_games(pending.values(), now, max_games)
    reader = fetch_evidence or fetch_final_evidence
    evidence = {}
    for entry in batch:
        gid = entry["game_id"]
        try:
            rows, dnp = reader(finals[gid])
            evidence[gid] = (rows, dnp, True)
        except (KeyError, ValueError, TypeError, AttributeError, RuntimeError,
                OSError, OverflowError):
            evidence[gid] = ([], set(), False)
    if not batch:
        return 0
    selected = pd.DataFrame([finals[g["game_id"]] for g in batch])
    matched = remote_settle_players(
        url, selected, fetch_boxscore=lambda g: evidence[str(g["game_id"])][0],
        settled_at=now)
    confirmed_count = 0
    review_count = 0
    checked = now if fixed_clock else max(now, pd.Timestamp.now(tz="UTC"))
    with connect(url) as conn:
        remaining = _pending(conn, now, evidence)
        for entry in batch:
            gid = entry["game_id"]
            _, dnp, verified = evidence[gid]
            unresolved = remaining.get(gid, {}).get("identities", set())
            confirmed = unresolved & dnp if verified else set()
            for pid, team in sorted(confirmed):
                conn.execute("""
                    INSERT INTO hoopzaro_player_dnp_evidence_v1
                    (game_id,player_id,team,observed_at,source)
                    VALUES (%s,%s,%s,%s,%s)
                    ON CONFLICT (game_id,player_id,team) DO NOTHING
                """, (gid,pid,team,checked,"ESPN final summary: didNotPlay=true"))
            confirmed_count += len(confirmed)
            missing = bool(unresolved - confirmed)
            attempts = min(MAX_ATTEMPTS, 1 + (
                0 if entry["state"] == "RESOLVED" else entry["attempts"]))
            state, due = next_retry(attempts, checked, missing, verified)
            review_count += int(state == "REVIEW_REQUIRED")
            reason = ("all_pending_classified" if not missing else
                      "verified_final_missing_player_rows" if verified else
                      "source_unverified_or_unavailable")
            conn.execute("""
                INSERT INTO hoopzaro_player_settlement_retry_v1
                (game_id,attempts,state,last_checked_at,next_retry_at,reason)
                VALUES (%s,%s,%s,%s,%s,%s)
                ON CONFLICT (game_id) DO UPDATE SET
                    attempts=EXCLUDED.attempts,state=EXCLUDED.state,
                    last_checked_at=EXCLUDED.last_checked_at,
                    next_retry_at=EXCLUDED.next_retry_at,reason=EXCLUDED.reason
            """, (gid,attempts,state,checked,due,reason))
        conn.commit()
    print(json.dumps({"tracker_stage": "player_retry_queue", "games_checked": len(batch),
        "eligible_pending_games": len(pending), "rows_settled": matched,
        "dnp_identities_confirmed": confirmed_count, "new_review_games": review_count}),
        file=sys.stderr, flush=True)
    return matched
