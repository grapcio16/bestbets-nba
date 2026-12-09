"""Basic, public team form from verified regular-season ESPN finals."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from bestbets_centre_standings import SEASON_YEAR
from bestbets_schedule_details import _verified_schedule_event

_SCOREBOARD_ZONE = ZoneInfo("America/New_York")
_SCOREBOARD_LIMIT = 500
_TEAM_SAMPLE = 10


def _event_result(event, month, cutoff, season_year):
    if not isinstance(event, dict):
        return None
    season = event.get("season")
    status = event.get("status")
    status_type = status.get("type") if isinstance(status, dict) else None
    if (not isinstance(season, dict) or season.get("type") != 2
            or season.get("year") != season_year or not isinstance(status_type, dict)
            or status_type.get("completed") is not True or status_type.get("state") != "post"):
        return None
    try:
        result = _verified_schedule_event(event)
        if result is None:
            return None
        start = datetime.fromisoformat(result["start"].replace("Z", "+00:00"))
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        return None
    if (start.tzinfo is None or start >= cutoff
            or start.astimezone(_SCOREBOARD_ZONE).strftime("%Y%m") != month
            or result["away_score"] == result["home_score"]):
        return None
    return start.astimezone(timezone.utc), result


def _team_samples(results):
    teams = {}
    for start, game in sorted(results, key=lambda pair: (pair[0], pair[1]["id"])):
        for side, other in (("away", "home"), ("home", "away")):
            score, allowed = game[f"{side}_score"], game[f"{other}_score"]
            teams.setdefault(game[side], []).append({
                "id": game["id"], "start_utc": start.isoformat(),
                "opponent": game[other], "points": score, "allowed": allowed,
                "won": score > allowed,
            })
    return {team: rows[-_TEAM_SAMPLE:] for team, rows in teams.items()}


def load_team_recent_results(*, now=None, season_year=SEASON_YEAR):
    """Read two shared monthly cache entries and keep incomplete coverage explicit."""
    from sources import ESPN_SCOREBOARD, memoized_json

    def espn_month_scoreboard(month, *, ttl_seconds):
        return memoized_json("espn-nba-scoreboard-month-" + month, ESPN_SCOREBOARD,
                             params={"dates": month, "limit": 500},
                             ttl_seconds=ttl_seconds, request_timeout=7)

    cutoff = now if now is not None else datetime.now(timezone.utc)
    if cutoff.tzinfo is None:
        raise ValueError("Team history cutoff requires a timezone")
    local = cutoff.astimezone(_SCOREBOARD_ZONE)
    previous = local.replace(day=1) - timedelta(days=1)
    months = (local.strftime("%Y%m"), previous.strftime("%Y%m"))
    seen = {}
    conflicting = set()
    stale = False
    coverage = "current"
    for index, month in enumerate(months):
        try:
            payload, meta = espn_month_scoreboard(month, ttl_seconds=20 * 60)
            events = payload.get("events") if isinstance(payload, dict) else None
            if not isinstance(events, list) or len(events) >= _SCOREBOARD_LIMIT:
                raise ValueError("Incomplete ESPN monthly scoreboard")
        except (OSError, RuntimeError, ValueError):
            if index == 0:
                coverage = "unavailable"
                break
            coverage = "partial"
            continue
        stale |= isinstance(meta, dict) and meta.get("stale") is True
        for event in events:
            entry = _event_result(event, month, cutoff, season_year)
            if entry is None:
                continue
            game = entry[1]
            key = game["id"]
            if key in seen and seen[key] != entry:
                conflicting.add(key)
            else:
                seen[key] = entry
    from teams import TEAM_FULL
    teams = _team_samples(entry for key, entry in seen.items() if key not in conflicting)
    missing = sorted(set(TEAM_FULL) - set(teams))
    if (conflicting or missing) and coverage == "current":
        coverage = "partial"
    return {
        "season_year": season_year, "coverage": coverage, "stale": stale,
        "as_of_utc": cutoff.astimezone(timezone.utc).isoformat(),
        "teams": teams,
        "missing_teams": missing,
    }
