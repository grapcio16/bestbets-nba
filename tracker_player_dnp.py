"""Explicit, separately authorized DNP reconciliation for PostgreSQL.

Default operation is read-only. No schema initialization, no forecast mutation,
no scheduled execution. A fresh exact-event ESPN audit is mandatory for each
apply. Actual played stats always take precedence over a historical DNP fact.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
import re

import pandas as pd

from tracker_player_backlog_audit import fetch_public_evidence
from tracker_postgres import connect

DNP_TABLE = "bestbets_player_dnp_evidence"
DNP_DDL = """
CREATE TABLE IF NOT EXISTS bestbets_player_dnp_evidence (
    season TEXT NOT NULL,
    game_id TEXT NOT NULL,
    player_id TEXT NOT NULL,
    team TEXT NOT NULL,
    start_utc TIMESTAMPTZ NOT NULL,
    away_score SMALLINT NOT NULL CHECK (away_score BETWEEN 55 AND 200),
    home_score SMALLINT NOT NULL CHECK (home_score BETWEEN 55 AND 200),
    verified_at_utc TIMESTAMPTZ NOT NULL,
    source TEXT NOT NULL CHECK (source = 'ESPN explicit didNotPlay'),
    CHECK (home_score <> away_score),
    PRIMARY KEY (season, game_id, player_id, team)
)
"""

# Fully unresolved forecast rows only. Any real stats on any model for the same
# identity override DNP, even if a different archived model remains pending.
PENDING_SQL = """
SELECT f.game_id,f.player_id,f.team,f.start_utc,COUNT(*)
FROM bestbets_player_forecasts f
WHERE f.season=%s AND f.start_utc >= %s AND f.start_utc < %s
  AND f.start_utc <= %s AND f.forecast_time_utc < f.start_utc
  AND f.pts_actual IS NULL AND f.reb_actual IS NULL AND f.ast_actual IS NULL
  AND f.fg3m_actual IS NULL AND f.minutes_actual IS NULL AND f.settled_at_utc IS NULL
  AND NOT EXISTS (
      SELECT 1 FROM bestbets_player_forecasts p
      WHERE p.season=f.season AND p.game_id=f.game_id AND p.player_id=f.player_id
        AND (p.pts_actual IS NOT NULL OR p.reb_actual IS NOT NULL OR p.ast_actual IS NOT NULL
             OR p.fg3m_actual IS NOT NULL OR p.minutes_actual IS NOT NULL
             OR p.settled_at_utc IS NOT NULL OR p.team<>f.team OR p.start_utc<>f.start_utc)
  )
GROUP BY f.game_id,f.player_id,f.team,f.start_utc
"""

INSERT_SQL = """
INSERT INTO bestbets_player_dnp_evidence
  (season,game_id,player_id,team,start_utc,away_score,home_score,verified_at_utc,source)
SELECT %s,c.game_id,c.player_id,c.team,c.start_utc,c.away_score,c.home_score,%s,
       'ESPN explicit didNotPlay'
FROM unnest(%s::text[],%s::text[],%s::text[],%s::timestamptz[],%s::smallint[],%s::smallint[])
  AS c(game_id,player_id,team,start_utc,away_score,home_score)
WHERE EXISTS (
  SELECT 1 FROM bestbets_player_forecasts f
  WHERE f.season=%s AND f.game_id=c.game_id AND f.player_id=c.player_id
    AND f.team=c.team AND f.start_utc=c.start_utc
    AND f.forecast_time_utc<f.start_utc AND f.start_utc<=%s
    AND f.pts_actual IS NULL AND f.reb_actual IS NULL AND f.ast_actual IS NULL
    AND f.fg3m_actual IS NULL AND f.minutes_actual IS NULL AND f.settled_at_utc IS NULL
)
AND NOT EXISTS (
  SELECT 1 FROM bestbets_player_forecasts p
  WHERE p.season=%s AND p.game_id=c.game_id AND p.player_id=c.player_id
    AND (p.pts_actual IS NOT NULL OR p.reb_actual IS NOT NULL OR p.ast_actual IS NOT NULL
         OR p.fg3m_actual IS NOT NULL OR p.minutes_actual IS NOT NULL
         OR p.settled_at_utc IS NOT NULL OR p.team<>c.team OR p.start_utc<>c.start_utc)
)
ON CONFLICT (season,game_id,player_id,team) DO NOTHING
"""


def bounds(season, first_date, last_date, now):
    if not re.fullmatch(r"20\d\d-\d\d", season):
        raise ValueError("invalid season")
    first = pd.to_datetime(first_date, utc=True, errors="raise").normalize()
    end = pd.to_datetime(last_date, utc=True, errors="raise").normalize() + pd.Timedelta(days=1)
    if pd.isna(first) or pd.isna(end) or not 0 < (end-first).days <= 32 or end > now:
        raise ValueError("use a completed historical window of at most 32 UTC days")
    return first.to_pydatetime(), end.to_pydatetime()


def _pending(conn, season, first, end, now):
    return conn.execute(PENDING_SQL, (season,first,end,now)).fetchall()


def verified_candidates(pending, finals, *, fetch_evidence=fetch_public_evidence):
    """Match exact season/window forecast identities to entirely verified finals."""
    games = {}
    duplicates = set()
    for game in finals.to_dict("records"):
        gid = str(game.get("game_id") or "")
        if gid in games:
            duplicates.add(gid)
        games[gid] = game
    pending_games = {str(r[0]) for r in pending}
    gids = sorted((pending_games & games.keys()) - duplicates)
    if len(gids)>250:
        raise ValueError("narrow date range")
    report_by_id = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for gid, report in zip(gids, pool.map(fetch_evidence, (games[g] for g in gids))):
            if (report.get("status")=="verified" and
                str(report.get("game_id"))==gid):
                report_by_id[gid] = {tuple(x) for x in report.get("explicit_dnp", [])}
    candidates = []
    missing = 0
    for gid,pid,team,start,n in pending:
        gid,pid,team=str(gid),str(pid),str(team)
        if gid not in report_by_id:
            missing += int(n)
            continue
        if (pid,team) not in report_by_id[gid]:
            continue
        g=games[gid]
        if (not gid.isdecimal() or not pid.isdecimal() or
            not pd.Timestamp(start)==pd.to_datetime(g["start_utc"],utc=True) or
            not team in (str(g["home"]),str(g["away"]))):
            continue
        candidates.append((gid,pid,team,start,int(g["away_score"]),int(g["home_score"]),int(n)))
    return candidates, {"pending_forecast_rows":sum(int(r[4]) for r in pending),
                        "verified_games":len(report_by_id),"unverified_forecast_rows":missing}


def _existing(conn, season):
    if conn.execute("SELECT to_regclass(%s)",(DNP_TABLE,)).fetchone()[0] is None:
        return set()
    return {tuple(r) for r in conn.execute(
        "SELECT game_id,player_id,team FROM bestbets_player_dnp_evidence WHERE season=%s",
        (season,)).fetchall()}


def reconcile(url, season, first_date, last_date, finals, *, apply=False,
              expected_new_identities=None, now=None, fetch_evidence=fetch_public_evidence):
    """Run read-only preview or authorized exact-count insert, never set actuals."""
    now = pd.to_datetime(now if now is not None else datetime.now(timezone.utc),utc=True)
    first,end=bounds(season,first_date,last_date,now)
    now=now.to_pydatetime()
    if apply and (type(expected_new_identities) is not int or expected_new_identities<0):
        raise ValueError("apply requires approved exact expected new identity count")
    with connect(url) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        pending=_pending(conn,season,first,end,now)
        existing=_existing(conn,season)
    candidates, summary=verified_candidates(pending,finals,fetch_evidence=fetch_evidence)
    new=[c for c in candidates if c[:3] not in existing]
    summary.update({"mode":"apply" if apply else "dry_run",
                    "verified_dnp_identities":len(candidates),
                    "verified_dnp_forecast_rows":sum(c[-1] for c in candidates),
                    "new_dnp_identities":len(new),
                    "new_dnp_forecast_rows":sum(c[-1] for c in new),
                    "already_recorded_identities":len(candidates)-len(new),
                    "inserted_identities":0})
    if not apply:
        return summary
    if expected_new_identities!=len(new):
        raise ValueError("preview count changed; no database writes")
    if summary["unverified_forecast_rows"]:
        raise ValueError("incomplete final evidence; no database writes")
    if not new:
        return summary
    with connect(url) as conn:
        # DDL and all inserts are one transaction. Recheck actuals AND count
        # at insert time. A concurrent settlement/count conflict rolls back.
        conn.execute(DNP_DDL)
        arrays=list(zip(*(c[:6] for c in new)))
        inserted=conn.execute(INSERT_SQL,
            (season,now,*(list(x) for x in arrays),season,now,season)).rowcount
        if inserted!=expected_new_identities:
            raise RuntimeError("candidate count changed; transaction rolled back")
        summary["inserted_identities"]=inserted
        conn.commit()
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season",required=True)
    parser.add_argument("--first-date",required=True)
    parser.add_argument("--last-date",required=True)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--expected-new-identities",type=int)
    args=parser.parse_args()
    url=os.environ.get("TRACKER_DATABASE_URL","")
    if not url:
        parser.error("TRACKER_DATABASE_URL required")
    try:
        from simulation_sources import historical_espn_results
        finals,notes=historical_espn_results(args.season,refresh=True,lookback_months=3)
        if notes or finals is None or finals.empty:
            raise RuntimeError("fresh final history unavailable")
        result=reconcile(url,args.season,args.first_date,args.last_date,finals,
            apply=args.apply,expected_new_identities=args.expected_new_identities)
        print(json.dumps(result,sort_keys=True),flush=True)
    except Exception as exc:
        # Do not log DSNs, internal player identities or database error details.
        print(json.dumps({"status":"failed","error_type":type(exc).__name__}),flush=True)
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
