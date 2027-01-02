"""Optional persistent PostgreSQL backend for BestBets pregame forecasts.

Configure TRACKER_DATABASE_URL via Streamlit Secrets, never GitHub. Without it
BestBets stays on temporary SQLite; no automatic migration or invented history.
Parameter-bound SQL, append-only forecasts, finalized games settled once.
"""
from __future__ import annotations

from datetime import datetime, timezone
import pandas as pd

from performance_tracker import COLUMNS, utc_timestamp

POSTGRES_DDL = """
CREATE TABLE IF NOT EXISTS bestbets_forecasts (
 game_id TEXT PRIMARY KEY,
 season TEXT NOT NULL,
 forecast_time_utc TIMESTAMPTZ NOT NULL,
 start_utc TIMESTAMPTZ NOT NULL,
 away TEXT NOT NULL,
 home TEXT NOT NULL,
 away_points DOUBLE PRECISION NOT NULL,
 home_points DOUBLE PRECISION NOT NULL,
 away_win_pct DOUBLE PRECISION NOT NULL,
 home_win_pct DOUBLE PRECISION NOT NULL,
 total_points DOUBLE PRECISION NOT NULL,
 source TEXT NOT NULL,
 warning TEXT NOT NULL DEFAULT '',
 away_score INTEGER,
 home_score INTEGER,
 settled_at_utc TIMESTAMPTZ,
 model_id TEXT NOT NULL DEFAULT 'legacy_v72'
);
CREATE INDEX IF NOT EXISTS bestbets_forecasts_start
 ON bestbets_forecasts(start_utc);
"""
MODEL_DDL = """
CREATE TABLE IF NOT EXISTS bestbets_forecasts_by_model (
 game_id TEXT NOT NULL,
 model_id TEXT NOT NULL,
 season TEXT NOT NULL,
 forecast_time_utc TIMESTAMPTZ NOT NULL,
 start_utc TIMESTAMPTZ NOT NULL,
 away TEXT NOT NULL,
 home TEXT NOT NULL,
 away_points DOUBLE PRECISION NOT NULL,
 home_points DOUBLE PRECISION NOT NULL,
 away_win_pct DOUBLE PRECISION NOT NULL,
 home_win_pct DOUBLE PRECISION NOT NULL,
 total_points DOUBLE PRECISION NOT NULL,
 source TEXT NOT NULL,
 warning TEXT NOT NULL DEFAULT '',
 away_score INTEGER,
 home_score INTEGER,
 settled_at_utc TIMESTAMPTZ,
 PRIMARY KEY (game_id,model_id)
);
CREATE INDEX IF NOT EXISTS bestbets_model_forecasts_start
 ON bestbets_forecasts_by_model(start_utc);
"""
PLAYER_DDL = """
CREATE TABLE IF NOT EXISTS bestbets_player_forecasts (
 game_id TEXT NOT NULL,
 model_id TEXT NOT NULL,
 player_id TEXT NOT NULL,
 season TEXT NOT NULL,
 forecast_time_utc TIMESTAMPTZ NOT NULL,
 start_utc TIMESTAMPTZ NOT NULL,
 team TEXT NOT NULL,
 player_name TEXT NOT NULL,
 pts_pred DOUBLE PRECISION NOT NULL,
 reb_pred DOUBLE PRECISION NOT NULL,
 ast_pred DOUBLE PRECISION NOT NULL,
 fg3m_pred DOUBLE PRECISION NOT NULL,
 minutes_pred DOUBLE PRECISION NOT NULL,
 sample_games INTEGER NOT NULL,
 source TEXT NOT NULL,
 pts_actual DOUBLE PRECISION,
 reb_actual DOUBLE PRECISION,
 ast_actual DOUBLE PRECISION,
 fg3m_actual DOUBLE PRECISION,
 minutes_actual DOUBLE PRECISION,
 settled_at_utc TIMESTAMPTZ,
 PRIMARY KEY (game_id,model_id,player_id)
);
CREATE INDEX IF NOT EXISTS bestbets_player_forecasts_start
 ON bestbets_player_forecasts(start_utc);
"""
QUARTER_DDL = """
CREATE TABLE IF NOT EXISTS bestbets_quarter_forecasts (
 game_id TEXT NOT NULL,
 model_id TEXT NOT NULL,
 quarter SMALLINT NOT NULL CHECK (quarter BETWEEN 1 AND 4),
 season TEXT NOT NULL,
 forecast_time_utc TIMESTAMPTZ NOT NULL,
 start_utc TIMESTAMPTZ NOT NULL,
 away TEXT NOT NULL,
 home TEXT NOT NULL,
 away_points DOUBLE PRECISION NOT NULL,
 home_points DOUBLE PRECISION NOT NULL,
 away_win_pct DOUBLE PRECISION NOT NULL,
 home_win_pct DOUBLE PRECISION NOT NULL,
 tie_pct DOUBLE PRECISION NOT NULL,
 away_sample INTEGER NOT NULL,
 home_sample INTEGER NOT NULL,
 source TEXT NOT NULL,
 away_actual SMALLINT,
 home_actual SMALLINT,
 settled_at_utc TIMESTAMPTZ,
 PRIMARY KEY (game_id,model_id,quarter)
);
CREATE INDEX IF NOT EXISTS bestbets_quarter_forecasts_start
 ON bestbets_quarter_forecasts(season, start_utc);
"""
RUN_MONITOR_DDL = """
CREATE TABLE IF NOT EXISTS bestbets_tracker_runs (
 run_id BIGSERIAL PRIMARY KEY,
 finished_at_utc TIMESTAMPTZ NOT NULL,
 season TEXT NOT NULL,
 team_new INTEGER NOT NULL,
 team_settled INTEGER NOT NULL,
 player_new INTEGER NOT NULL,
 player_settled INTEGER NOT NULL,
 player_games_checked INTEGER NOT NULL,
 player_games_projected INTEGER NOT NULL,
 player_status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS bestbets_tracker_runs_latest
 ON bestbets_tracker_runs(season, finished_at_utc DESC);
"""


def connect(url):
    if not url or not str(url).startswith(("postgresql://","postgres://")):
        raise ValueError("TRACKER_DATABASE_URL musi wskazywać PostgreSQL")
    import psycopg  # imported ONLY when remote DB configured
    conn=psycopg.connect(str(url),connect_timeout=8)
    # Do not log URLs or messages that could expose credentials.
    return conn


def init_remote(conn):
    for ddl in (POSTGRES_DDL, MODEL_DDL, PLAYER_DDL, QUARTER_DDL, RUN_MONITOR_DDL):
        for statement in ddl.split(";"):
            if statement.strip():
                conn.execute(statement)
    # Preserve old game-only records. Never erase or modify a frozen forecast.
    conn.execute("""
        INSERT INTO bestbets_forecasts_by_model
        (game_id,model_id,season,forecast_time_utc,start_utc,away,home,
        away_points,home_points,away_win_pct,home_win_pct,total_points,
        source,warning,away_score,home_score,settled_at_utc)
        SELECT game_id,COALESCE(model_id,'legacy_v72'),season,forecast_time_utc,
        start_utc,away,home,away_points,home_points,away_win_pct,
        home_win_pct,total_points,source,warning,away_score,home_score,
        settled_at_utc FROM bestbets_forecasts
        WHERE TRUE
        ON CONFLICT (game_id,model_id) DO NOTHING
    """)
    conn.commit()


def remote_store(url,season,summaries,captured_at=None):
    stamp=utc_timestamp(captured_at if captured_at is not None
                        else datetime.now(timezone.utc))
    stored=0
    invalid=0
    with connect(url) as conn:
        init_remote(conn)
        for s in summaries:
            try:
                gid=str(s["game_id"]).strip()
                start=utc_timestamp(s["start_utc"])
                h,a=float(s["home_points"]),float(s["away_points"])
                ph,pa=float(s["home_win_pct"]),float(s["away_win_pct"])
                total=float(s["total_points"])
                if (not gid.isdecimal() or len(gid)>20 or start<=stamp or
                    not 60<h<180 or not 60<a<180 or not 120<total<360 or
                    abs(h+a-total)>.25 or not 0<=ph<=100 or
                    not 0<=pa<=100 or abs(ph+pa-100)>.2):
                    invalid+=1
                    continue
                cursor=conn.execute(
                    """INSERT INTO bestbets_forecasts_by_model
                    (game_id,model_id,season,forecast_time_utc,start_utc,away,home,
                    away_points,home_points,away_win_pct,home_win_pct,total_points,
                    source,warning)
                    SELECT %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s WHERE clock_timestamp() < %s
                    ON CONFLICT (game_id,model_id) DO NOTHING""",
                    (gid,str(s.get("model_id") or "legacy_v72")[:40],
                     str(season),stamp.to_pydatetime(),start.to_pydatetime(),
                     str(s["away"]),str(s["home"]),a,h,pa,ph,total,
                     str(s.get("source") or "unknown"),
                     str(s.get("warning") or "")[:500], start.to_pydatetime()))
                stored+=cursor.rowcount
            except (ValueError,TypeError,KeyError,OverflowError):
                invalid+=1
                continue
        conn.commit()
    return {"saved":stored,"duplicates_or_rejected":len(summaries)-stored,
            "invalid_or_past":invalid,"conflicts_or_expired":len(summaries)-stored-invalid}


TEAM_SETTLEMENT_BATCH_SIZE = 256


def remote_settle(url, completed_games, settled_at=None):
    """Grade only unresolved, pregame records against verified final scores.

    Select pending game keys once, then bind bounded batches. Never revisit
    settled actuals; conflicting duplicate final scores stay unresolved.
    """
    from math import isfinite

    if completed_games is None or completed_games.empty:
        return 0
    stamp = utc_timestamp(settled_at if settled_at is not None
                          else datetime.now(timezone.utc)).to_pydatetime()
    actuals, conflicting = {}, set()
    for game in completed_games.to_dict("records"):
        try:
            if float(game.get("status_code") or 0) != 3:
                continue
            gid = str(game.get("game_id") or "")
            a,h = float(game["away_score"]),float(game["home_score"])
            if (not gid.isascii() or not gid.isdecimal() or len(gid)>20
                    or not all(isfinite(x) and x==int(x) and 55<=x<=200
                               for x in (a,h)) or a==h):
                continue
            scores = (int(a),int(h))
            if gid in actuals and actuals[gid]!=scores:
                conflicting.add(gid)
            actuals[gid]=scores
        except (ValueError,TypeError,KeyError,OverflowError):
            continue
    for gid in conflicting:
        actuals.pop(gid,None)
    if not actuals:
        return 0
    count=0
    with connect(url) as conn:
        init_remote(conn)
        pending=conn.execute("""
            SELECT DISTINCT game_id FROM bestbets_forecasts_by_model
            WHERE away_score IS NULL AND home_score IS NULL
              AND settled_at_utc IS NULL
              AND forecast_time_utc < start_utc AND start_utc <= %s
        """,(stamp,)).fetchall()
        candidates=sorted({str(row[0]) for row in pending} & actuals.keys())
        for offset in range(0,len(candidates),TEAM_SETTLEMENT_BATCH_SIZE):
            keys=candidates[offset:offset+TEAM_SETTLEMENT_BATCH_SIZE]
            cur=conn.execute("""
                UPDATE bestbets_forecasts_by_model AS f
                SET away_score=a.away_score,home_score=a.home_score,
                    settled_at_utc=%s
                FROM unnest(%s::text[],%s::integer[],%s::integer[])
                  AS a(game_id,away_score,home_score)
                WHERE f.game_id=a.game_id
                  AND f.away_score IS NULL AND f.home_score IS NULL
                  AND f.settled_at_utc IS NULL
                  AND f.forecast_time_utc < f.start_utc AND f.start_utc <= %s
            """,(stamp,keys,[actuals[g][0] for g in keys],
                  [actuals[g][1] for g in keys],stamp))
            count+=cur.rowcount
        conn.commit()
    return count


def _report_frame(records):
    """Normalize PostgreSQL rows without duplicate column labels."""
    df=pd.DataFrame(records)
    if df.empty:
        return pd.DataFrame(columns=COLUMNS)
    for col in ("forecast_time_utc","start_utc","settled_at_utc"):
        df[col]=pd.to_datetime(df[col],errors="coerce",utc=True).astype(str)
    # COLUMNS already contains model_id. Duplicating this label makes the
    # administrator's groupby("model_id") fail with a ValueError as soon as
    # the PostgreSQL archive contains a forecast.
    return df.reindex(columns=COLUMNS)


def remote_read(url,season=None):
    from psycopg.rows import dict_row
    with connect(url) as conn:
        init_remote(conn)
        with conn.cursor(row_factory=dict_row) as cur:
            if season:
                cur.execute("""SELECT * FROM bestbets_forecasts_by_model WHERE season=%s
                             ORDER BY start_utc DESC""",(str(season),))
            else:
                cur.execute("SELECT * FROM bestbets_forecasts_by_model ORDER BY start_utc DESC")
            records=cur.fetchall()
    return _report_frame(records)


def remote_store_players(url, season, forecasts, captured_at=None):
    """Freeze one player/model/game prediction, strictly before tipoff."""
    from math import isfinite
    from player_simulation_tracker import MODEL_ID
    from simulation_shadow_v76 import SHADOW_PLAYER_MODEL_ID
    from tracker_player_out_shadow import OUT_SHADOW_MODEL_ID
    allowed_models = {MODEL_ID, SHADOW_PLAYER_MODEL_ID, OUT_SHADOW_MODEL_ID}

    stamp = utc_timestamp(captured_at if captured_at is not None
                          else datetime.now(timezone.utc))
    saved = 0
    paired_control_games = {}
    with connect(url) as conn:
        init_remote(conn)
        for row in forecasts:
            try:
                gid, pid = str(row["game_id"]), str(row["player_id"])
                model_id = str(row["model_id"])
                team = str(row["team"])
                name = str(row["player_name"]).strip()
                start = utc_timestamp(row["start_utc"])
                sample = int(row["sample_games"])
                vals = [float(row[key]) for key in (
                    "pts_pred", "reb_pred", "ast_pred", "fg3m_pred", "minutes_pred")]
                if (model_id not in allowed_models or not gid.isdecimal()
                    or not pid.isdecimal() or max(len(gid), len(pid)) > 20
                    or not team or len(team) > 4 or not name or len(name) > 100
                    or start <= stamp or sample < 3 or sample > 100
                    or not all(isfinite(v) for v in vals)
                    or not all(0 <= v <= limit for v, limit in zip(vals, (80, 35, 30, 15, 50)))):
                    continue
                if model_id == OUT_SHADOW_MODEL_ID:
                    # An OUT research sample is archived only against the
                    # control's first same-cycle frozen game snapshot.
                    # A later injury report cannot be compared as though it
                    # was known when an earlier control forecast was captured.
                    if gid not in paired_control_games:
                        paired_control_games[gid] = bool(conn.execute("""
                            SELECT COUNT(*)>0 AND COALESCE(bool_and(forecast_time_utc=%s),FALSE)
                            FROM bestbets_player_forecasts
                            WHERE season=%s AND game_id=%s AND model_id=%s
                        """,(stamp.to_pydatetime(),str(season),gid,MODEL_ID)).fetchone()[0])
                    if not paired_control_games[gid]:
                        continue
                cur = conn.execute("""
                    INSERT INTO bestbets_player_forecasts
                    (game_id,model_id,player_id,season,forecast_time_utc,start_utc,
                     team,player_name,pts_pred,reb_pred,ast_pred,fg3m_pred,
                     minutes_pred,sample_games,source)
                    SELECT %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s WHERE clock_timestamp() < %s
                    ON CONFLICT (game_id,model_id,player_id) DO NOTHING
                """, (gid, model_id, pid, str(season), stamp.to_pydatetime(),
                      start.to_pydatetime(), team, name, *vals, sample,
                      str(row.get("source") or "ESPN")[:160], start.to_pydatetime()))
                saved += cur.rowcount
            except (KeyError, ValueError, TypeError, OverflowError):
                continue
        conn.commit()
    return {"saved": saved, "duplicates_or_rejected": len(forecasts)-saved}


# Bounded sets of exact event/athlete/team identities.
PLAYER_SETTLEMENT_BATCH_SIZE = 256


def remote_settle_players(url, completed_games, *, fetch_boxscore=None, settled_at=None):
    """Attach verified final boxscores by ESPN game AND athlete ID.

    No match (including DNP) stays NULL. We do not assume missing=0.
    Fetch only final games having still-unsettled player forecasts.
    """
    from espn_player_data import fetch_boxscore as official_boxscore

    if completed_games is None or completed_games.empty:
        return 0
    stamp = utc_timestamp(settled_at if settled_at is not None
                          else datetime.now(timezone.utc))
    finals = {}
    for game in completed_games.to_dict("records"):
        try:
            if int(game.get("status_code") or 0) != 3:
                continue
            gid = str(game["game_id"])
            if (not gid.isdecimal() or not 55 <= int(game["home_score"]) <= 200
                    or not 55 <= int(game["away_score"]) <= 200):
                continue
            if utc_timestamp(game["start_utc"]) > stamp:
                continue
            finals[gid] = game
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    if not finals:
        return 0
    with connect(url) as conn:
        init_remote(conn)
        # Select exact unresolved identities, not just games. Repeated
        # settlement must not issue UPDATEs for already graded athletes.
        pending = {}
        for gid, pid, team in conn.execute("""
            SELECT DISTINCT game_id, player_id, team FROM bestbets_player_forecasts
            WHERE pts_actual IS NULL AND forecast_time_utc < start_utc
              AND start_utc <= %s
        """, (stamp.to_pydatetime(),)).fetchall():
            pending.setdefault(str(gid), set()).add((str(pid), str(team)))
    reader = fetch_boxscore or official_boxscore
    updates = {}
    for gid in sorted(pending.keys() & finals.keys()):
        try:
            player_rows = reader(finals[gid])
        except (KeyError, ValueError, TypeError, OverflowError, RuntimeError,
                OSError, ConnectionError, TimeoutError):
            continue
        for row in player_rows:
            try:
                if str(row.get("GAME_ID")) != gid:
                    continue
                pid = str(row.get("PLAYER_ID") or "")
                team = str(row.get("TEAM_ABBREVIATION") or "")
                if (pid, team) not in pending[gid]:
                    continue
                pts, reb, ast = (float(row[name]) for name in ("PTS", "REB", "AST"))
                minutes = float(row["MIN"])
                fg3m = row.get("FG3M")
                fg3m = float(fg3m) if fg3m is not None else None
                # Some verified ESPN boxscores publish PTS/REB/AST before the
                # 3-point split. Keep the verified stats and leave 3PM NULL.
                if fg3m is not None and not 0 <= fg3m <= 20:
                    fg3m = None
                if (not pid.isdecimal() or not 0 < minutes <= 60
                    or not all(0 <= val <= limit for val, limit in (
                        (pts, 100), (reb, 50), (ast, 40)))):
                    continue
                # Preserve the old first-valid-row semantics for duplicate
                # identities: subsequent UPDATEs could never replace actuals.
                updates.setdefault((gid,pid,team),(pts,reb,ast,fg3m,minutes))
            except (KeyError, ValueError, TypeError, OverflowError):
                continue
    matched = 0
    if updates:
        with connect(url) as conn:
            init_remote(conn)
            keys = sorted(updates)
            for offset in range(0,len(keys),PLAYER_SETTLEMENT_BATCH_SIZE):
                batch = keys[offset:offset+PLAYER_SETTLEMENT_BATCH_SIZE]
                values = [updates[key] for key in batch]
                cursor = conn.execute("""
                    UPDATE bestbets_player_forecasts AS f SET
                    pts_actual=a.pts,reb_actual=a.reb,ast_actual=a.ast,fg3m_actual=a.fg3m,
                    minutes_actual=a.minutes,settled_at_utc=%s
                    FROM unnest(%s::text[],%s::text[],%s::text[],
                                %s::double precision[],%s::double precision[],
                                %s::double precision[],%s::double precision[],
                                %s::double precision[])
                    AS a(game_id,player_id,team,pts,reb,ast,fg3m,minutes)
                    WHERE f.game_id=a.game_id AND f.player_id=a.player_id AND f.team=a.team
                      AND f.pts_actual IS NULL AND f.forecast_time_utc < f.start_utc
                      AND f.start_utc <= %s
                """, (stamp.to_pydatetime(),*[list(col) for col in zip(*batch)],
                      *[list(col) for col in zip(*values)],stamp.to_pydatetime()))
                matched += cursor.rowcount
            conn.commit()
    return matched


def remote_read_players(url, season=None):
    """Read-only admin evaluation input; never exposed to public sessions."""
    from psycopg.rows import dict_row

    with connect(url) as conn:
        init_remote(conn)
        with conn.cursor(row_factory=dict_row) as cur:
            if season:
                cur.execute("""SELECT * FROM bestbets_player_forecasts
                    WHERE season=%s ORDER BY start_utc DESC""", (str(season),))
            else:
                cur.execute("SELECT * FROM bestbets_player_forecasts ORDER BY start_utc DESC")
            records = cur.fetchall()
    return pd.DataFrame(records)


def remote_record_tracker_run(url, summary):
    """Write a small, credential-free heartbeat after a completed worker cycle."""
    player = summary.get("player_tracking") or {}
    status = ("ok" if player.get("status", "ok") == "ok"
              else "temporarily_unavailable")

    def counter(value):
        number = int(value or 0)
        if not 0 <= number <= 100000:
            raise ValueError("Niepoprawna liczba wyników trackera")
        return number

    stamp = datetime.now(timezone.utc)
    with connect(url) as conn:
        init_remote(conn)
        conn.execute("""INSERT INTO bestbets_tracker_runs
            (finished_at_utc,season,team_new,team_settled,player_new,
             player_settled,player_games_checked,player_games_projected,player_status)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (stamp, str(summary["season"]),
             counter(summary.get("new_pregame_snapshots")),
             counter(summary.get("matched_forecast_rows_settled")),
             counter(player.get("new_player_snapshots")),
             counter(player.get("player_rows_settled")),
             counter(player.get("pregame_games_checked")),
             counter(player.get("games_with_player_projections")), status))
        conn.commit()
    return {"recorded": True}


# DNP facts are optional and additive: never initialize the sidecar here.
# A later actual or a conflicting identity overrides the DNP fact for all
# models. Keep the legacy pending count (all ungraded rows) compatible.
_DNP_EFFECTIVE = """
f.pts_actual IS NULL AND f.reb_actual IS NULL AND f.ast_actual IS NULL
AND f.fg3m_actual IS NULL AND f.minutes_actual IS NULL AND f.settled_at_utc IS NULL
AND f.forecast_time_utc < f.start_utc AND f.start_utc <= %s
AND EXISTS (
    SELECT 1 FROM bestbets_player_dnp_evidence d
    WHERE d.season=f.season AND d.game_id=f.game_id AND d.player_id=f.player_id
      AND d.team=f.team AND d.start_utc=f.start_utc
)
AND NOT EXISTS (
    SELECT 1 FROM bestbets_player_forecasts p
    WHERE p.season=f.season AND p.game_id=f.game_id AND p.player_id=f.player_id
      AND (p.pts_actual IS NOT NULL OR p.reb_actual IS NOT NULL OR p.ast_actual IS NOT NULL
           OR p.fg3m_actual IS NOT NULL OR p.minutes_actual IS NOT NULL
           OR p.settled_at_utc IS NOT NULL OR p.team<>f.team OR p.start_utc<>f.start_utc)
)
"""


def _player_status_counts(conn, season, as_of=None):
    """Admin-only aggregate counts in one snapshot, with optional DNP evidence."""
    clock = utc_timestamp(as_of if as_of is not None
                          else datetime.now(timezone.utc)).to_pydatetime()
    exists, readable = conn.execute("""SELECT
        to_regclass('bestbets_player_dnp_evidence') IS NOT NULL,
        COALESCE(has_table_privilege(to_regclass('bestbets_player_dnp_evidence'),'SELECT'),false)
        """).fetchone()
    predicate = _DNP_EFFECTIVE if exists and readable else "FALSE"
    params = (clock, clock, str(season)) if exists and readable else (clock, str(season))
    # predicate is a fixed module-owned SQL fragment, never request input.
    total, played, future, dnp = map(int, conn.execute(f"""
        SELECT COUNT(*) AS total,
          COUNT(*) FILTER (WHERE f.pts_actual IS NOT NULL) AS played,
          COUNT(*) FILTER (WHERE f.pts_actual IS NULL AND f.start_utc > %s) AS not_started,
          COUNT(*) FILTER (WHERE {predicate}) AS dnp_verified
        FROM bestbets_player_forecasts f WHERE f.season=%s
        """, params).fetchone())
    pending = total-played
    if exists and not readable:
        # Do not silently misclassify unavailable evidence as zero DNP.
        return {"saved":total,"settled":played,"pending":pending,
                "dnp_verified":None,"unresolved":None,"not_started":future,
                "unresolved_started":None}
    return {"saved":total,"settled":played,"pending":pending,
            "dnp_verified":dnp,"unresolved":pending-dnp,"not_started":future,
            "unresolved_started":pending-dnp-future}


def remote_tracker_status(url, season):
    """Read-only summary for the admin panel; counts are forecast ROWS."""
    with connect(url) as conn:
        init_remote(conn)
        last = conn.execute("""SELECT finished_at_utc,team_new,team_settled,
            player_new,player_settled,player_games_checked,
            player_games_projected,player_status
            FROM bestbets_tracker_runs WHERE season=%s
            ORDER BY finished_at_utc DESC LIMIT 1""", (str(season),)).fetchone()
        team = conn.execute("""SELECT COUNT(*),
            COUNT(*) FILTER (WHERE home_score IS NOT NULL AND away_score IS NOT NULL)
            FROM bestbets_forecasts_by_model WHERE season=%s""", (str(season),)).fetchone()
        players = _player_status_counts(conn, season)
    team_total, team_settled = map(int, team or (0, 0))
    result = {
        "season": str(season),
        "team": {"saved": team_total, "settled": team_settled,
                 "pending": team_total-team_settled},
        "players": players,
        "last_run_utc": None, "last_run_age_hours": None,
        "stale": None, "last_player_status": None, "last_cycle": None,
    }
    if last:
        stamp = utc_timestamp(last[0])
        age = max(0.0, (datetime.now(timezone.utc)-stamp.to_pydatetime()).total_seconds()/3600)
        result.update({
            "last_run_utc": stamp.strftime("%Y-%m-%d %H:%M"),
            "last_run_age_hours": round(age, 1),
            "stale": age > 10,
            "last_player_status": str(last[7]),
            "last_cycle": {
                "team_new": int(last[1]), "team_settled": int(last[2]),
                "player_new": int(last[3]), "player_settled": int(last[4]),
                "player_games_checked": int(last[5]),
                "player_games_projected": int(last[6]),
            },
        })
    return result


def remote_store_quarters(url, season, forecasts, captured_at=None):
    """Freeze only complete quartet predictions matching an archived parent."""
    from math import isfinite
    from simulation_quarter_shadow import MODEL_IDS

    stamp = utc_timestamp(captured_at if captured_at is not None
                          else datetime.now(timezone.utc))
    groups = {}
    for f in forecasts:
        key = (str(f.get("game_id") or ""), str(f.get("base_model_id") or ""))
        groups.setdefault(key, []).append(f)

    saved = 0
    with connect(url) as conn:
        init_remote(conn)
        valid_groups = set()
        for (gid, parent_id), items in groups.items():
            if (parent_id not in MODEL_IDS or len(items) != 4
                    or {item.get("quarter") for item in items} != {1, 2, 3, 4}
                    or not gid.isdecimal()):
                continue
            # The parent complete-game forecast must already be frozen.
            parent = conn.execute("""
                SELECT home_points,away_points,start_utc,home,away
                FROM bestbets_forecasts_by_model
                WHERE game_id=%s AND model_id=%s
            """, (gid, parent_id)).fetchone()
            if parent is None:
                continue
            try:
                home_total = sum(float(item["home_points"]) for item in items)
                away_total = sum(float(item["away_points"]) for item in items)
                start = utc_timestamp(items[0]["start_utc"])
                if (start <= stamp or start != utc_timestamp(parent[2])
                        or any(item.get("model_id") != MODEL_IDS[parent_id]
                               or str(item.get("home")) != str(parent[3])
                               or str(item.get("away")) != str(parent[4])
                               for item in items)
                        or abs(home_total - float(parent[0])) > .15
                        or abs(away_total - float(parent[1])) > .15):
                    continue
            except (KeyError, ValueError, TypeError, OverflowError):
                continue
            valid_groups.add((gid, parent_id))

        for f in forecasts:
            try:
                gid = str(f["game_id"])
                base_id = str(f["base_model_id"])
                if (gid, base_id) not in valid_groups:
                    continue
                start = utc_timestamp(f["start_utc"])
                q = int(f["quarter"])
                home, away = float(f["home_points"]), float(f["away_points"])
                hp, ap, tie = (float(f[key]) for key in
                               ("home_win_pct", "away_win_pct", "tie_pct"))
                n_h, n_a = int(f["home_sample"]), int(f["away_sample"])
                if (not gid.isdecimal() or len(gid) > 20 or start <= stamp
                        or f.get("model_id") != MODEL_IDS[base_id] or not 1 <= q <= 4
                        or not all(isfinite(x) for x in (home, away, hp, ap, tie))
                        or not 8 <= home <= 55 or not 8 <= away <= 55
                        or min(hp, ap, tie) < 0 or max(hp, ap, tie) > 100
                        or abs(hp + ap + tie - 100) > .15
                        or min(n_h, n_a) < 6):
                    continue
                cur = conn.execute("""
                    INSERT INTO bestbets_quarter_forecasts
                    (game_id,model_id,quarter,season,forecast_time_utc,start_utc,
                     away,home,away_points,home_points,away_win_pct,home_win_pct,
                     tie_pct,away_sample,home_sample,source)
                    SELECT %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s WHERE clock_timestamp() < %s
                    ON CONFLICT (game_id,model_id,quarter) DO NOTHING
                """, (gid,str(f["model_id"]),q,str(season),stamp.to_pydatetime(),
                      start.to_pydatetime(),str(f["away"]),str(f["home"]),
                      away,home,ap,hp,tie,n_a,n_h,str(f["source"])[:220], start.to_pydatetime()))
                saved += cur.rowcount
            except (ValueError, TypeError, KeyError, OverflowError):
                continue
        conn.commit()
    return {"saved": saved, "duplicates_or_rejected": len(forecasts)-saved}


# One bounded SQL round-trip can settle every pending model for up to 256
# verified game/quarter keys. Keep the existing immutable actuals and cutoff.
QUARTER_SETTLEMENT_BATCH_SIZE = 256


def remote_settle_quarters(url, completed_games, settled_at=None):
    """Grade verified regulation quarters without revisiting settled keys."""
    from simulation_quarter_shadow import complete_quarter_history

    stamp = utc_timestamp(settled_at if settled_at is not None
                          else datetime.now(timezone.utc))
    verified = complete_quarter_history(completed_games, stamp)
    if verified.empty:
        return 0
    captured = stamp.to_pydatetime()
    actuals = {}
    for game in verified.to_dict("records"):
        gid = str(game.get("game_id") or "")
        if not gid.isdecimal():
            continue
        for q in range(1, 5):
            actuals[(gid, q)] = (int(game[f"away_q{q}"]), int(game[f"home_q{q}"]))
    if not actuals:
        return 0

    settled = 0
    with connect(url) as conn:
        init_remote(conn)
        pending = conn.execute("""
            SELECT DISTINCT game_id, quarter FROM bestbets_quarter_forecasts
            WHERE away_actual IS NULL AND home_actual IS NULL
              AND settled_at_utc IS NULL
              AND forecast_time_utc < start_utc AND start_utc <= %s
        """, (captured,)).fetchall()
        candidates = sorted(set((str(gid), int(q)) for gid, q in pending) & actuals.keys())
        for offset in range(0, len(candidates), QUARTER_SETTLEMENT_BATCH_SIZE):
            keys = candidates[offset:offset + QUARTER_SETTLEMENT_BATCH_SIZE]
            # Values are bound as arrays, never interpolated into SQL.
            cur = conn.execute("""
                UPDATE bestbets_quarter_forecasts AS f
                SET away_actual = a.away_actual, home_actual = a.home_actual,
                    settled_at_utc = %s
                FROM unnest(%s::text[], %s::smallint[],
                            %s::smallint[], %s::smallint[])
                    AS a(game_id, quarter, away_actual, home_actual)
                WHERE f.game_id = a.game_id AND f.quarter = a.quarter
                  AND f.away_actual IS NULL AND f.home_actual IS NULL
                  AND f.settled_at_utc IS NULL
                  AND f.forecast_time_utc < f.start_utc AND f.start_utc <= %s
            """, (captured, [gid for gid, _ in keys], [q for _, q in keys],
                  [actuals[key][0] for key in keys], [actuals[key][1] for key in keys],
                  captured))
            settled += cur.rowcount
        conn.commit()
    return settled


def remote_read_quarters(url, season=None):
    from psycopg.rows import dict_row

    with connect(url) as conn:
        init_remote(conn)
        with conn.cursor(row_factory=dict_row) as cur:
            if season is not None:
                cur.execute("""SELECT * FROM bestbets_quarter_forecasts
                    WHERE season=%s ORDER BY start_utc DESC,quarter""",
                    (str(season),))
            else:
                cur.execute("""SELECT * FROM bestbets_quarter_forecasts
                    ORDER BY start_utc DESC,quarter""")
            records = cur.fetchall()
    return pd.DataFrame(records)

