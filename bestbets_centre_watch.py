"""Bounded public watched-player last appearance. No season history or paid averages."""
from __future__ import annotations

import math
import re
import pandas as pd

from teams import TEAM_FULL
from bestbets_free_analyses import ALIASES


def watch_targets(ids, catalog, leaders):
    """Only trusted public roster/leader identities; never arbitrary browser names."""
    if not isinstance(ids, list):
        return []
    allowed = {}
    players = (catalog or {}).get("players", []) if isinstance(catalog, dict) else []
    leaders = leaders if isinstance(leaders, list) else []
    players = players if isinstance(players, list) else []
    for row in [*leaders, *players]:
        if not isinstance(row, dict):
            continue
        pid = str(row.get("id") or row.get("athlete_id") or "")
        name = str(row.get("name") or "").strip()
        team = str(row.get("team") or "").upper()
        team = ALIASES.get(team, team)
        if re.fullmatch(r"[0-9]{1,12}", pid) and 0 < len(name) <= 90 and team in TEAM_FULL:
            allowed[pid] = {"id": pid, "name": name, "team": team}
    selected = []
    seen = set()
    for raw in ids[:3]:
        pid = str(raw)
        if pid in allowed and pid not in seen:
            selected.append(allowed[pid])
            seen.add(pid)
    return selected


def latest_verified_appearance(logs, metadata, athlete_id, team_results, now=None):
    """Require a confirmed final from the current shared ESPN team history."""
    if not isinstance(logs, pd.DataFrame) or logs.empty or not isinstance(team_results, dict):
        return None
    required = {"PLAYER_ID", "GAME_ID", "GAME_DATE", "TEAM_ABBREVIATION", "MIN", "PTS", "REB", "AST"}
    if not required.issubset(logs.columns) or team_results.get("season_year") != 2027:
        return None
    cutoff = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
    if cutoff.tzinfo is None:
        return None
    finals = {}
    for team, games in (team_results.get("teams") or {}).items():
        if team not in TEAM_FULL or not isinstance(games, list):
            continue
        for g in games:
            if not isinstance(g, dict):
                continue
            gid = str(g.get("id") or "")
            start = pd.to_datetime(g.get("start_utc"), utc=True, errors="coerce")
            if (not re.fullmatch(r"[0-9]{6,15}", gid) or pd.isna(start) or start >= cutoff or
                    g.get("opponent") not in TEAM_FULL or g.get("opponent") == team or
                    not isinstance(g.get("won"), bool)):
                continue
            finals[(gid, team)] = (start, g["opponent"])
    rows = []
    for row in logs.to_dict("records"):
        if str(row.get("PLAYER_ID")) != str(athlete_id):
            continue
        key = (str(row.get("GAME_ID")), str(row.get("TEAM_ABBREVIATION")))
        game = finals.get(key)
        if game is None:
            continue
        start, opponent = game
        date = pd.to_datetime(row.get("GAME_DATE"), utc=True, errors="coerce")
        if pd.isna(date) or date >= cutoff or abs((date-start).total_seconds()) > 86400:
            continue
        if row.get("OPPONENT") and row["OPPONENT"] != opponent:
            continue
        try:
            values = [float(row[k]) for k in ("MIN", "PTS", "REB", "AST")]
        except (ValueError, TypeError, OverflowError):
            continue
        if not all(math.isfinite(v) and v >= 0 for v in values) or values[0] <= 0 or not all(v.is_integer() for v in values[1:]):
            continue
        rows.append((start, key[0], {"date": start.tz_convert("Europe/Warsaw").date().isoformat(), "game_id": key[0],
                                     "team": key[1], "opponent": opponent,
                                     "pts": int(values[1]), "reb": int(values[2]), "ast": int(values[3])}))
    if not rows:
        return None
    _, _, result = max(rows, key=lambda x: (x[0], x[1]))
    meta = metadata if isinstance(metadata, dict) else {}
    return {**result, "source": "ESPN", "partial": bool(meta.get("partial") or team_results.get("coverage") != "current"),
            "stale": bool(meta.get("stale") or team_results.get("stale"))}
