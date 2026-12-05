"""Browser-local NBA schedule helpers; all source instants are UTC."""
from datetime import datetime, time, timedelta, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

import pandas as pd

COMMON_ZONES = ("UTC", "Europe/Warsaw", "Europe/London", "America/New_York",
                "America/Los_Angeles", "Asia/Tokyo", "Australia/Sydney")


def choices():
    """Searchable full IANA database, with stable fallbacks on limited machines."""
    return ["Automatyczna"] + sorted(set(available_timezones()) | set(COMMON_ZONES))


def resolve_zone(selected="Automatyczna", browser=None):
    candidate = browser if selected in ("Automatyczna", "", None) else selected
    try:
        return ZoneInfo(str(candidate or "UTC"))
    except (ZoneInfoNotFoundError, TypeError, ValueError, KeyError):
        return timezone.utc


def localize(values, zone):
    """UTC instant -> civil datetime in selected zone (including DST)."""
    result = pd.to_datetime(values, utc=True, errors="coerce")
    if isinstance(result, pd.Series):
        return result.dt.tz_convert(zone)
    if isinstance(result, pd.DatetimeIndex):
        return result.tz_convert(zone)
    return result.tz_convert(zone) if not pd.isna(result) else result


def _local_midnight_utc(day, zone):
    midnight = pd.Timestamp(datetime.combine(day, time.min))
    unambiguous = midnight.tz_localize(zone, ambiguous="NaT", nonexistent="NaT")
    if not pd.isna(unambiguous):
        return unambiguous.tz_convert("UTC")
    first = midnight.tz_localize(zone, ambiguous=True, nonexistent="NaT")
    if pd.isna(first):
        # A gap at midnight can be shorter than an hour or span a whole day.
        # IANA transitions have second precision. Find the first valid clock time.
        missing, valid = 0, 24 * 60 * 60
        while valid - missing > 1:
            offset = (missing + valid) // 2
            candidate = midnight + pd.Timedelta(seconds=offset)
            if pd.isna(candidate.tz_localize(zone, ambiguous=True, nonexistent="NaT")):
                missing = offset
            else:
                valid = offset
        midnight += pd.Timedelta(seconds=valid)
        first = midnight.tz_localize(zone, ambiguous=True)
    other = midnight.tz_localize(zone, ambiguous=False)
    return min(first, other).tz_convert("UTC")


def local_day_start_end(day, zone):
    """Return the UTC boundaries of a civil day, including midnight transitions."""
    return _local_midnight_utc(day, zone), _local_midnight_utc(day + timedelta(days=1), zone)


def games_on_day(games, day, zone):
    if games is None or games.empty:
        return games.copy() if isinstance(games, pd.DataFrame) else pd.DataFrame()
    start, end = local_day_start_end(day, zone)
    when = pd.to_datetime(games["start_utc"], utc=True, errors="coerce")
    return games.loc[(when >= start) & (when < end)].copy()


def format_local_date(ts, zone, pattern="%d.%m.%Y %H:%M"):
    t = localize(ts, zone)
    return t.strftime(pattern) if not pd.isna(t) else "—"


def read_display_preferences(event, session_epoch):
    """Accept allowlisted display settings only for the current session epoch."""
    epoch = event.get("session_epoch")
    settings = event.get("settings")
    if type(epoch) is not int or epoch != session_epoch or not isinstance(settings, dict):
        return None

    language, zone, clock = (settings.get(key) for key in ("language", "timeZone", "hourCycle"))
    if (language not in ("", "pl", "en") or clock not in ("", "h12", "h23")
            or not isinstance(zone, str) or len(zone) > 100):
        return None
    if zone:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_+/-]*", zone):
            return None
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError):
            return None

    return {"language": language, "timeZone": zone, "hourCycle": clock}
