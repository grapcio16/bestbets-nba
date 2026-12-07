"""Verified future fixtures and descriptive opponent context for Player Props."""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import re
from statistics import mean

import pandas as pd

from bestbets_free_analyses import completed, identifier, integer, team_code
from core import minute_value
from espn_player_data import ALIASES, verified_threes
from premium_team_stats import _box_stat
from teams import TEAM_FULL


HORIZON_DAYS = 14
BOX_CACHE_LIMIT = 20
BOX_WARM_LIMIT = 4
BOX_PREFIXES = ("espn-final-summary-", "bb-free-final-summary-v1-")
BOX_TTL = 100 * 86400
MARKETS = ("PTS", "REB", "AST", "FG3M", "FG3A", "PRA", "MIN")
BOX_MARKETS = ("REB", "AST", "FG3M", "FG3A", "PRA")
BLOCKED_STATUS = re.compile(r"postpon|cancel|suspend|delay|resched|tbd|przeło|odwoł", re.I)


def _utc(value):
    try:
        stamp = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return stamp.tz_convert("UTC") if pd.notna(stamp) and stamp.tzinfo is not None else None


def _completed(event, competition):
    try:
        return completed(event, competition)
    except (AttributeError, TypeError):
        return False


def next_props_fixtures(schedule, asof):
    """Select the nearest verified matchup within a bounded UTC window."""
    required = {"game_id", "start_utc", "home", "away", "status_code"}
    clock = _utc(asof)
    if clock is None or not isinstance(schedule, pd.DataFrame) or not required.issubset(schedule):
        return {}
    by_id = defaultdict(set)
    horizon = clock + timedelta(days=HORIZON_DAYS)
    for row in schedule.to_dict("records"):
        game_id = str(row["game_id"])
        start = _utc(row["start_utc"])
        home, away = str(row["home"]), str(row["away"])
        if not identifier(game_id) or start is None or home not in TEAM_FULL or away not in TEAM_FULL or home == away:
            continue
        scheduled = integer(row["status_code"], 3) == 1 and not BLOCKED_STATUS.search(str(row.get("status", "")))
        by_id[game_id].add((start, home, away, scheduled))

    candidates = defaultdict(list)
    for game_id, rows in by_id.items():
        for start, home, away, scheduled in rows:
            if not scheduled or not clock < start <= horizon:
                continue
            for team, opponent, venue in ((home, away, "home"), (away, home, "away")):
                candidates[team].append({
                    "game_id": game_id, "start_utc": start, "opponent": opponent,
                    "venue": venue, "game": f"{away} @ {home}", "ambiguous": len(rows) > 1,
                })
    result = {}
    for team, games in candidates.items():
        kickoff = min(g["start_utc"] for g in games)
        first = [g for g in games if g["start_utc"] == kickoff]
        result[team] = first[0] if len(first) == 1 and not first[0]["ambiguous"] else {"ambiguous": True}
    return result


def _regular_final(event, season_year, asof):
    """A provider-declared NBA regular-season final with both sides verified."""
    if not isinstance(event, dict):
        return None
    season = event.get("season")
    games = event.get("competitions")
    if (not isinstance(season, dict) or integer(season.get("year"), 2100) != season_year
            or integer(season.get("type"), 10) != 2 or not isinstance(games, list)
            or len(games) != 1 or not isinstance(games[0], dict)):
        return None
    comp = games[0]
    game_id = str(event.get("id") or "")
    if not identifier(game_id) or str(comp.get("id") or "") != game_id:
        return None
    try:
        if not _completed(event, comp):
            return None
        start = _utc(comp.get("date"))
        reported_start = event.get("date")
        if (start is None or start >= asof or
                (reported_start is not None and reported_start != comp.get("date") and _utc(reported_start) != start)):
            return None
        sides = comp["competitors"]
        if not isinstance(sides, list) or len(sides) != 2:
            return None
        teams = {side["homeAway"]: (team_code(side), integer(side.get("score"), 220)) for side in sides}
        if set(teams) != {"home", "away"}:
            return None
    except (AttributeError, KeyError, TypeError, ValueError):
        return None
    home, hs = teams["home"]
    away, aws = teams["away"]
    if home not in TEAM_FULL or away not in TEAM_FULL or home == away or hs == aws or not hs or not aws:
        return None
    return game_id, start, home, away, hs, aws


def _cached_calendar(season_year, asof, read_cache):
    by_id = defaultdict(set)
    full = True
    for month in pd.period_range(f"{season_year - 1}-10", asof.strftime("%Y-%m"), freq="M"):
        day = month.strftime("%Y%m")
        key = "espn-nba-scoreboard-month-" + day
        choices = [read_cache(key, 45 * 60), read_cache("sim-finished-scoreboard-" + day, 45 * 60)]
        usable = []
        for payload, meta in choices:
            stamp = _utc(meta.get("timestamp")) if isinstance(meta, dict) else None
            events = payload.get("events") if isinstance(payload, dict) else None
            if stamp is not None and stamp <= asof and isinstance(events, list):
                usable.append((stamp, events, bool(meta.get("stale"))))
        if not usable:
            full = False
            continue
        _, current, stale = max(usable, key=lambda candidate: candidate[0])
        current_ids = set()
        month_ids = set()
        for _, events, _ in usable:
            for event in events:
                final = _regular_final(event, season_year, asof)
                if final:
                    by_id[final[0]].add(final)
                    month_ids.add(final[0])
                    if events is current:
                        current_ids.add(final[0])
                elif events is current:
                    if not isinstance(event, dict):
                        full = False
                        continue
                    season = event.get("season") or {}
                    fixtures = event.get("competitions") or []
                    fixture = fixtures[0] if isinstance(fixtures, list) and fixtures else {}
                    if (isinstance(season, dict) and integer(season.get("type"), 10) == 2
                            and _completed(event, fixture)):
                        full = False
        full &= not stale and bool(current) and len(current) < 500 and month_ids == current_ids
    full &= all(len(rows) == 1 for rows in by_id.values())
    finals = sorted((next(iter(rows)) for rows in by_id.values() if len(rows) == 1),
                    key=lambda row: (row[1], row[0]))
    return finals, full


def _team_box(payload, final, season_year, asof):
    try:
        if _regular_final(payload.get("header"), season_year, asof) != final:
            return {}
        blocks = payload["boxscore"]["teams"]
        if not isinstance(blocks, list) or len(blocks) != 2:
            return {}
        by_team = {team_code(block): block["statistics"] for block in blocks}
    except (AttributeError, KeyError, TypeError):
        return {}
    if set(by_team) != {final[2], final[3]}:
        return {}
    result = {}
    for team, items in by_team.items():
        if not isinstance(items, list):
            return {}
        values = {item.get("name"): item.get("displayValue", item.get("value"))
                  for item in items if isinstance(item, dict) and isinstance(item.get("name"), str)}
        made, attempts = verified_threes({
            "3PT": values.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted"),
            "3PM": values.get("threePointFieldGoalsMade"),
            "3PA": values.get("threePointFieldGoalsAttempted"),
        })
        reb = _box_stat(items, ("totalRebounds", "rebounds", "REB"))
        ast = _box_stat(items, ("assists", "AST"))
        result[team] = {"REB": integer(reb, 100), "AST": integer(ast, 80),
                        "FG3M": integer(made, 70), "FG3A": integer(attempts, 80)}
    return result


def _warm_recent_boxes(games, read_cache):
    """Reuse the same success and short failure caches as Simulation Lab."""
    from espn_player_data import _obtain_final_boxscore

    missing = []
    for gid, start, home, away, _, _ in games[-BOX_WARM_LIMIT:]:
        if all(read_cache(prefix + gid, BOX_TTL)[0] is None for prefix in BOX_PREFIXES):
            missing.append({"game_id": gid, "start_utc": start, "home": home, "away": away})
    if missing:
        with ThreadPoolExecutor(max_workers=BOX_WARM_LIMIT) as executor:
            list(executor.map(_obtain_final_boxscore, missing))


def _box_allowed(final, year, clock, observed_through, read_cache):
    """Resolve each team's allowed statistics independently across cache copies."""
    gid, _, home, away, hs, aws = final
    evidence = {team: defaultdict(set) for team in (home, away)}
    for prefix in BOX_PREFIXES:
        raw, meta = read_cache(prefix + gid, BOX_TTL)
        observed = _utc(meta.get("timestamp")) if isinstance(meta, dict) else None
        if observed is None or observed > observed_through:
            continue
        stats = _team_box(raw, final, year, clock)
        if not stats:
            continue
        for defense, offense, points in ((home, away, aws), (away, home, hs)):
            allowed = evidence[defense]
            values = stats[offense]
            for market, value in values.items():
                if value is not None and stats[defense][market] is not None:
                    allowed[market].add(value)
            if all(values[m] is not None and stats[defense][m] is not None for m in ("REB", "AST")):
                allowed["PRA"].add(points + values["REB"] + values["AST"])
    return {
        team: {
            market: next(iter(values)) for market, values in allowed.items()
            if len(values) == 1 and (market != "PRA" or all(len(allowed[m]) == 1 for m in ("REB", "AST")))
        }
        for team, allowed in evidence.items()
    }


def _allowed_rank(totals, opponent):
    total = totals[opponent]
    position = 1 + sum(value < total for value in totals.values())
    last_tied_position = sum(value <= total for value in totals.values())
    band = "difficult" if last_tied_position <= 10 else "easier" if position >= 21 else "neutral"
    return {"position": position, "teams": len(totals), "games_per_team": 10, "band": band,
            "direction": "fewest_allowed_first", "rules_version": 1}


def _league_ranks(by_team, opponent, full, box_allowed):
    if not full or set(by_team) != set(TEAM_FULL):
        return {}
    recent = {team: games[-10:] for team, games in by_team.items()}
    if any(len({game[1] for game in games}) != 10 for games in recent.values()):
        return {}

    totals = {"PTS": {team: sum(game[5] if team == game[2] else game[4] for game in games)
                      for team, games in recent.items()}}
    totals.update({market: dict.fromkeys(recent, 0) for market in BOX_MARKETS})
    required = defaultdict(list)
    for team, games in recent.items():
        for final in games:
            required[final].append(team)

    comparable = set(BOX_MARKETS)
    # Read each shared final once. A market stops qualifying at its first
    # missing result, so an empty box cache never triggers a league-wide scan.
    for final in sorted(required, key=lambda row: (row[1], row[0]), reverse=True):
        allowed = box_allowed(final)
        for team in required[final]:
            comparable.intersection_update(allowed[team])
            for market in comparable:
                totals[market][team] += allowed[team][market]
        if not comparable:
            break
    return {market: _allowed_rank(totals[market], opponent) for market in comparable | {"PTS"}}


def opponent_context(opponent, season, asof, read_cache, *, warm=False):
    """Build descriptive profiles from ESPN. Warm only on entitled, live searches."""
    clock = _utc(asof)
    if clock is None or opponent not in TEAM_FULL or not isinstance(season, str) or not re.fullmatch(r"20\d\d-\d\d", season):
        return {}
    year = int(season.split("-")[0]) + 1
    if not year - 1 <= clock.year <= year or season[-2:] != str(year)[-2:]:
        return {}
    finals, full = _cached_calendar(year, clock, read_cache)
    by_team = defaultdict(list)
    for final in finals:
        by_team[final[2]].append(final)
        by_team[final[3]].append(final)
    games = by_team.get(opponent, [])
    observed_through = clock
    if warm:
        _warm_recent_boxes(games, read_cache)
        observed_through = pd.Timestamp.now(tz="UTC")
    observed_boxes = {}

    def box_allowed(final):
        gid = final[0]
        if gid not in observed_boxes:
            observed_boxes[gid] = _box_allowed(final, year, clock, observed_through, read_cache)
        return observed_boxes[gid]

    samples = defaultdict(list)
    samples["PTS"] = [(gid, start, aws if opponent == home else hs)
                      for gid, start, home, _, hs, aws in games]
    for final in games[-BOX_CACHE_LIMIT:]:
        samples_for_game = box_allowed(final)[opponent]
        for market, value in samples_for_game.items():
            samples[market].append((final[0], final[1], value))

    ranks = _league_ranks(by_team, opponent, full, box_allowed)
    profiles = {}
    latest_ids = {row[0] for row in games[-10:]}
    for market in MARKETS:
        rows = samples[market]
        n = len(rows)
        recent = [value for gid, _, value in rows if gid in latest_ids]
        profiles[market] = {
            "status": "not_applicable" if market == "MIN" else "observed" if n else "missing",
            "unit": None if market == "MIN" else "opposing_team_per_game",
            "n": n, "known_team_finals": len(games),
            "coverage": ("not_applicable" if market == "MIN" else "complete" if n and full and n == len(games)
                         else "partial" if n else "missing"),
            "season": round(mean(value for _, _, value in rows), 2) if n else None,
            "last10": round(mean(recent), 2) if recent else None,
            "last10_n": len(recent), "last10_known_finals": len(latest_ids),
            "range_utc": [rows[0][1].isoformat(), rows[-1][1].isoformat()] if n else None,
            "rank": ranks.get(market),
        }
    return {"version": 1, "opponent": opponent, "asof_utc": clock.isoformat(), "season": season,
            "box_observed_through_utc": observed_through.isoformat(),
            "season_phase": "regular", "overtime": "included_per_game", "source": "ESPN",
            "markets": profiles}


def player_h2h(logs, player_id, opponent, season, asof):
    """Expose recorded matchups only for the verified ID and exact opponent."""
    clock = _utc(asof)
    from season_props import season_window

    required = {"PLAYER_ID", "GAME_DATE", "GAME_ID"}
    if (clock is None or not identifier(player_id) or opponent not in TEAM_FULL
            or not isinstance(logs, pd.DataFrame) or not required.issubset(logs)):
        return {}
    start = season_window(season)
    games = defaultdict(set)
    for row in logs.to_dict("records"):
        code = str(row.get("OPPONENT") or "").strip().upper()
        matchup = re.fullmatch(r"([A-Z]{2,4})\s+(?:vs\.?|@)\s+([A-Z]{2,4})", str(row.get("MATCHUP", "")), re.I)
        if code in ("", "NAN", "NONE", "<NA>") and matchup:
            team, other = (part.upper() for part in matchup.groups())
            if ALIASES.get(team, team) in TEAM_FULL:
                code = other
        stamp = _utc(row["GAME_DATE"])
        gid = str(row["GAME_ID"])
        if str(row["PLAYER_ID"]) != player_id or ALIASES.get(code, code) != opponent:
            continue
        if stamp is None or not start <= stamp < clock or not identifier(gid):
            continue
        minute = minute_value(row.get("MIN"))
        if not 0 < minute <= 70:
            continue
        values = {k: integer(row.get(k), 180) for k in MARKETS if k not in ("PRA", "MIN")}
        if values["FG3M"] is not None and values["FG3A"] is not None and values["FG3M"] > values["FG3A"]:
            values["FG3M"] = values["FG3A"] = None
        if all(values[k] is not None for k in ("PTS", "REB", "AST")):
            values["PRA"] = values["PTS"] + values["REB"] + values["AST"]
        values["MIN"] = float(minute)
        games[gid].add((stamp, tuple(values.get(market) for market in MARKETS)))
    verified = sorted((next(iter(rows)) for rows in games.values() if len(rows) == 1), key=lambda row: row[0])
    result = {}
    for index, market in enumerate(MARKETS):
        history = [{"start_utc": stamp.isoformat(), "value": values[index]}
                   for stamp, values in verified if values[index] is not None]
        result[market] = {"n": len(history), "status": "observed" if history else "missing", "games": history}
    return result
