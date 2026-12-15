"""Opt-in durable cache for verified final player boxscores, scheduled worker only."""
from __future__ import annotations

import json
from collections import OrderedDict
from copy import deepcopy
from threading import Lock
from datetime import timedelta

import pandas as pd

TTL = timedelta(days=14)
MAX_BYTES = 128 * 1024
MEMORY_LIMIT = 128
DDL = """CREATE TABLE IF NOT EXISTS hoopzaro_final_player_cache_v1 (
    game_id TEXT PRIMARY KEY,
    observed_at TIMESTAMPTZ NOT NULL,
    payload JSONB NOT NULL
)"""
FIELDS = (
    "PLAYER_NAME", "PLAYER_ID", "TEAM_ABBREVIATION", "GAME_ID", "GAME_DATE",
    "MATCHUP", "OPPONENT", "POSITION", "MIN", "PTS", "REB", "AST",
    "FG3M", "FG3A", "FGA", "OREB", "DREB", "TOV",
)


def game_key(game, now):
    start = pd.to_datetime(game["start_utc"], utc=True)
    gid = str(game["game_id"])
    home, away = str(game["home"]), str(game["away"])
    hs, aws = int(game["home_score"]), int(game["away_score"])
    if (int(game["status_code"]) != 3 or pd.isna(start) or start >= now
            or not gid.isdecimal() or len(gid) > 20 or home == away
            or not 2 <= len(home) <= 3 or not 2 <= len(away) <= 3
            or not 55 <= hs <= 200 or not 55 <= aws <= 200 or hs == aws):
        raise ValueError("unverified final fixture")
    return {"game_id": gid, "start_utc": start.isoformat(), "home": home,
            "away": away, "home_score": hs, "away_score": aws}


class IncompleteBoxscore(ValueError):
    """Structurally valid but not complete enough for permanent reuse."""


def complete_payload(key, rows):
    """Only store unique played identities and complete, score-matching teams."""
    if not isinstance(rows, list) or len(rows) > 50:
        raise ValueError("invalid boxscore shape")
    totals = {key["home"]: 0, key["away"]: 0}
    counts = dict.fromkeys(totals, 0)
    minutes = dict.fromkeys(totals, 0.0)
    seen, clean = set(), []
    for row in rows:
        team, pid = str(row["TEAM_ABBREVIATION"]), str(row["PLAYER_ID"])
        if (team not in totals or not pid.isdecimal() or len(pid) > 20
                or pid in seen or str(row["GAME_ID"]) != key["game_id"]
                or pd.to_datetime(row["GAME_DATE"], utc=True)
                != pd.Timestamp(key["start_utc"])
                or not isinstance(row.get("PLAYER_NAME"), str)
                or not row["PLAYER_NAME"].strip()):
            raise ValueError("invalid boxscore identity")
        seen.add(pid)
        for field, low, high in (("MIN", 0, 60), ("PTS", 0, 100),
                                 ("REB", 0, 50), ("AST", 0, 40)):
            value = float(row[field])
            if not low <= value <= high or (field == "MIN" and value <= 0):
                raise ValueError("invalid player statistic")
            if field != "MIN" and not value.is_integer():
                raise ValueError("fractional player count")
        totals[team] += int(row["PTS"])
        counts[team] += 1
        minutes[team] += float(row["MIN"])
        clean.append({field: row.get(field) for field in FIELDS})
    if any(totals[team] > key[side + "_score"]
           for side,team in (("home",key["home"]),("away",key["away"]))):
        raise ValueError("player points exceed final score")
    if (len(rows) < 10 or min(counts.values()) < 5
            or totals[key["home"]] != key["home_score"]
            or totals[key["away"]] != key["away_score"]):
        raise IncompleteBoxscore("incomplete team scoring")
    # Each team plays 240 regulation player-minutes plus 25 per overtime.
    # ESPN rounds some minute fields, so permit a small team-wide rounding gap.
    overtime = round((minutes[key["home"]] - 240) / 25)
    expected = 240 + 25 * overtime
    if overtime < 0 or overtime > 6 or any(
            abs(value - expected) > 5 for value in minutes.values()):
        raise IncompleteBoxscore("incomplete team minutes")
    payload = {"schema": 1, "source": "ESPN verified final player boxscore",
               "game": key, "rows": clean}
    if len(json.dumps(payload, allow_nan=False).encode("utf-8")) > MAX_BYTES:
        raise ValueError("oversized boxscore")
    return payload


class FinalBoxscoreCache:
    """One instance per worker; no public UI or live injury/schedule caching."""

    def __init__(self, url, *, connect=None, fetch=None, clock=None):
        if connect is None:
            from tracker_postgres import connect
        if fetch is None:
            from tracker_player_retry import fetch_final_evidence
            fetch = fetch_final_evidence
        self._url, self._connect, self._fetch = url, connect, fetch
        self._clock = clock or (lambda: pd.Timestamp.now(tz="UTC"))
        self._lock = Lock()
        self._memory = OrderedDict()
        self._counts = dict.fromkeys(
            ("hits", "memory_hits", "db_hits", "misses", "source_fetches", "source_errors",
             "cache_errors", "stored", "partial_not_stored", "invalid_source"), 0)
        self._enabled = True
        try:
            with self._connect(self._url) as conn:
                conn.execute(DDL)
                conn.commit()
        except Exception:
            self._enabled = False
            self._count("cache_errors")

    def _count(self, field):
        with self._lock:
            self._counts[field] += 1

    def summary(self):
        with self._lock:
            return {**self._counts, "storage_available": self._enabled}

    def _memory_read(self, key, now):
        with self._lock:
            cached = self._memory.get(key["game_id"])
            if cached is None:
                return None
            observed, original_key, rows = cached
            if original_key != key or not now-TTL <= observed <= now:
                self._memory.pop(key["game_id"], None)
                return None
            self._memory.move_to_end(key["game_id"])
            return deepcopy(rows)

    def _remember(self, key, observed, rows):
        with self._lock:
            existing = self._memory.get(key["game_id"])
            if existing is not None and existing[0] > observed:
                return
            self._memory[key["game_id"]] = (observed, deepcopy(key), deepcopy(rows))
            self._memory.move_to_end(key["game_id"])
            while len(self._memory) > MEMORY_LIMIT:
                self._memory.popitem(last=False)

    def _read(self, key, now):
        if not self._enabled:
            return None
        try:
            with self._connect(self._url) as conn:
                record = conn.execute("""
                    SELECT observed_at,payload FROM hoopzaro_final_player_cache_v1
                    WHERE game_id=%s AND observed_at BETWEEN %s AND %s
                """, (key["game_id"], now-TTL, now)).fetchone()
            if record is None:
                return None
            observed, payload = record
            if (not now-TTL <= pd.to_datetime(observed, utc=True) <= now
                    or pd.to_datetime(observed, utc=True) <= pd.Timestamp(key["start_utc"])
                    or payload.get("schema") != 1
                    or payload.get("source") != "ESPN verified final player boxscore"
                    or payload.get("game") != key):
                return None
            return pd.to_datetime(observed, utc=True), complete_payload(key, payload["rows"])["rows"]
        except Exception:
            self._count("cache_errors")
            return None

    def _write(self, key, payload, observed):
        if not self._enabled:
            return
        try:
            with self._connect(self._url) as conn:
                cursor = conn.execute("""
                    INSERT INTO hoopzaro_final_player_cache_v1
                        (game_id,observed_at,payload) VALUES (%s,%s,%s::jsonb)
                    ON CONFLICT (game_id) DO UPDATE SET
                        observed_at=EXCLUDED.observed_at,payload=EXCLUDED.payload
                    WHERE hoopzaro_final_player_cache_v1.observed_at
                          < EXCLUDED.observed_at
                """, (key["game_id"], observed,
                      json.dumps(payload, allow_nan=False)))
                conn.commit()
            if cursor.rowcount > 0:
                self._count("stored")
        except Exception:
            self._count("cache_errors")

    def read_rows(self, game):
        """Cache miss fetches fresh, verified evidence; never returns stale fallback."""
        now = pd.to_datetime(self._clock(), utc=True)
        key = game_key(game, now)
        local = self._memory_read(key, now)
        if local is not None:
            self._count("hits")
            self._count("memory_hits")
            return local
        cached = self._read(key, now)
        if cached is not None:
            observed, rows = cached
            self._remember(key, observed, rows)
            self._count("hits")
            self._count("db_hits")
            return rows
        self._count("misses")
        self._count("source_fetches")
        try:
            rows, _ = self._fetch(game)
        except Exception:
            self._count("source_errors")
            return []
        try:
            payload = complete_payload(key, rows)
        except IncompleteBoxscore:
            # Only structurally valid but incomplete evidence may continue
            # through the existing matchup coverage checks.
            self._count("partial_not_stored")
            return rows
        except (ValueError, KeyError, TypeError, OverflowError):
            self._count("invalid_source")
            return []
        observed = pd.to_datetime(self._clock(), utc=True)
        self._write(key, payload, observed)
        self._remember(key, observed, payload["rows"])
        return payload["rows"]
