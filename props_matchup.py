"""Player Props only. Public ESPN team totals, independent of player projections."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
import re

import pandas as pd
import streamlit as st

from sources import ESPN_SCOREBOARD, memoized_json, parse_espn_schedule, parse_nba_schedule, NBA_CDN_SCHEDULE
from teams import TEAM_FULL

FIELDS = {"REB": "rebounds", "AST": "assists", "FG3M": "threePointFieldGoalsMade",
          "FG3A": "threePointFieldGoalsAttempted"}


def next_fixture(rows, team, now):
    if team not in TEAM_FULL:
        return None
    valid = []
    for row in rows:
        home, away = row["home"], row["away"]
        if team not in (home, away) or home == away or not {home, away} <= TEAM_FULL.keys():
            continue
        if row["status_code"] != 1 or re.search(
                r"postpon|ppd|cancel|suspend|delay|tbd|tba|reschedul", str(row["status"]), re.I):
            continue
        if row["start_utc"] > now:
            valid.append(row)
    if not valid:
        return None
    match = min(valid, key=lambda x: x["start_utc"])
    home = match["home"] == team
    opponent = match["away" if home else "home"]
    return dict(opponent=opponent, opponent_full=TEAM_FULL[opponent],
                venue="HOME" if home else "AWAY", fixture_id=match["game_id"],
                tipoff=match["start_utc"].isoformat(),
                next_game=match["start_utc"].tz_convert("Europe/Warsaw").strftime("%d.%m %H:%M"))


def totals(side):
    stats = {item["name"]: item.get("displayValue") for item in side.get("statistics", []) if "name" in item}
    values = {"PTS": side.get("score"), **{k: stats.get(v) for k, v in FIELDS.items()}}
    result = {k: int(v) for k, v in values.items() if str(v).isdecimal()}
    if all(k in result for k in ("PTS", "REB", "AST")):
        result["PRA"] = result["PTS"] + result["REB"] + result["AST"]
    return result


def defense_table(games, events, now, complete=True):
    # Every final contributes the opposing side's totals, never the player's own line.
    allowed = defaultdict(list)
    seen = set()
    for game in sorted(games, key=lambda g: g["start_utc"], reverse=True):
        gid = game["game_id"]
        event = events.get(gid, {})
        if not gid or gid in seen or game["status_code"] != 3 or game["start_utc"] >= now:
            continue
        if event.get("season", {}).get("type") != 2:
            continue
        comp = event["competitions"][0]
        if not comp.get("status", event.get("status", {})).get("type", {}).get("completed"):
            continue
        if re.search(r"cup\s*(?:-\s*)?(?:championship|finals?\b)", str(comp.get("notes", "")), re.I):
            continue
        sides = {c["homeAway"]: c for c in comp["competitors"]}
        if not {game["away"], game["home"]} <= TEAM_FULL.keys():
            continue
        seen.add(gid)
        for side, other in (("home", "away"), ("away", "home")):
            allowed[game[side]].append(totals(sides[other]))
    result = defaultdict(dict)
    for market in ("PTS", *FIELDS, "PRA"):
        averages = {}
        for team, rows in allowed.items():
            values = [row.get(market) for row in rows]
            if complete and None not in values:
                averages[team] = mean(values)
            recent = values[:10]
            result[team][market] = {
                "avg": averages.get(team),
                "l10": mean(recent) if complete and len(recent) == 10 and None not in recent else None,
            }
        if averages.keys() == TEAM_FULL.keys():
            for team, avg in averages.items():
                result[team][market]["rank"] = 1 + sum(x < avg for x in averages.values())
    return dict(result)


def _month(pair):
    ym, current = pair
    key = ("espn-nba-scoreboard-month-" if ym >= current else "sim-finished-scoreboard-") + ym
    try:
        feed, meta = memoized_json(key, ESPN_SCOREBOARD, params={"dates": ym, "limit": 500},
                                   ttl_seconds=300 if ym >= current else 86400, request_timeout=5)
        if not meta.get("stale") and 0 < len(feed.get("events", [])) < 500:
            return feed["events"]
    except (RuntimeError, ValueError, TypeError):
        pass
    return []


@st.cache_data(ttl=180, max_entries=3, show_spinner=False)
def league(season, current):
    start = season[:4] + "-10"
    months = pd.period_range(start, pd.Period(current, freq="M") + 1, freq="M").strftime("%Y%m")
    with ThreadPoolExecutor(max_workers=4) as pool:
        batches = list(pool.map(_month, [(m, current) for m in months]))
    events = {str(e["id"]): e for batch in batches for e in batch if e.get("id")}
    rows = parse_espn_schedule({"events": list(events.values())}).to_dict("records")
    future = []
    for row in rows:
        event = events[row["game_id"]]
        status = event["competitions"][0].get("status") or event.get("status", {})
        if row["status_code"] == 1 and status.get("type", {}).get("name") == "STATUS_SCHEDULED":
            future.append(row)
    return future, defense_table(rows, events, pd.Timestamp.now(tz="UTC"), all(batches[:-1]))


def context(team, season):
    now = pd.Timestamp.now(tz="UTC")
    try:
        rows, stats = league(season, now.strftime("%Y%m"))
        fixture = next_fixture(rows, team, now)
        if not fixture:
            raw, meta = memoized_json("nba-current-season-schedule", NBA_CDN_SCHEDULE,
                                      ttl_seconds=300, request_timeout=5)
            frame = parse_nba_schedule(raw)
            if not meta.get("stale"):
                fixture = next_fixture(frame.to_dict("records"), team, now)
        if fixture:
            metrics = stats.get(fixture["opponent"], {})
            return dict(**fixture, allowed=metrics)
    except (KeyError, AttributeError, IndexError, ValueError, TypeError, RuntimeError):
        # A feed outage must not invalidate an otherwise verified player history.
        pass
    return dict(opponent="", opponent_full="", next_game="", venue="", tipoff="", fixture_id="",
                allowed={})
