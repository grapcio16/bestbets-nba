"""Bounded post-settlement evidence worker, no forecast mutations or schema creation.

Only current recent verified finals; explicit DNP or matching complete overtime
linescores. Missing, stale, contradictory or absent evidence remains pending.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pandas as pd

from espn_player_data import ALIASES, ESPN_SUMMARY
from tracker_player_backlog_audit import classify_final_player_evidence
from tracker_player_dnp import PENDING_SQL, INSERT_SQL, _existing
from tracker_postgres import connect

LOOKBACK_HOURS = 48
MAX_EVENTS = 24
DNP = "bestbets_player_dnp_evidence"
OT = "bestbets_quarter_overtime_evidence"

QUARTER_PENDING = """
SELECT q.game_id,q.start_utc,q.away,q.home,COUNT(*)
FROM bestbets_quarter_forecasts q
WHERE q.season=%s AND q.start_utc>=%s AND q.start_utc<=%s
  AND q.forecast_time_utc<q.start_utc
  AND q.away_actual IS NULL AND q.home_actual IS NULL AND q.settled_at_utc IS NULL
  AND NOT EXISTS (SELECT 1 FROM bestbets_quarter_overtime_evidence e
      WHERE e.season=q.season AND e.game_id=q.game_id)
  AND NOT EXISTS (SELECT 1 FROM bestbets_quarter_forecasts p
      WHERE p.season=q.season AND p.game_id=q.game_id
      AND (p.start_utc<>q.start_utc OR p.away<>q.away OR p.home<>q.home
           OR p.away_actual IS NOT NULL OR p.home_actual IS NOT NULL OR p.settled_at_utc IS NOT NULL))
GROUP BY q.game_id,q.start_utc,q.away,q.home
"""

QUARTER_INSERT = """
INSERT INTO bestbets_quarter_overtime_evidence
(season,game_id,start_utc,away,home,away_final,home_final,regulation_tie,
 overtime_periods,away_periods,home_periods,verified_at_utc,source)
SELECT %s,v.gid,v.start_utc,v.away,v.home,v.af,v.hf,v.tie,v.ot,v.ap,v.hp,
       %s,'ESPN scoreboard + summary'
FROM (VALUES (%s::text,%s::timestamptz,%s::text,%s::text,%s::smallint,
              %s::smallint,%s::smallint,%s::smallint,%s::smallint[],%s::smallint[]))
    AS v(gid,start_utc,away,home,af,hf,tie,ot,ap,hp)
WHERE EXISTS (SELECT 1 FROM bestbets_quarter_forecasts q
    WHERE q.season=%s AND q.game_id=v.gid AND q.start_utc=v.start_utc
      AND q.away=v.away AND q.home=v.home AND q.forecast_time_utc<q.start_utc
      AND q.start_utc<=%s AND q.away_actual IS NULL AND q.home_actual IS NULL AND q.settled_at_utc IS NULL)
AND NOT EXISTS (SELECT 1 FROM bestbets_quarter_forecasts q
    WHERE q.season=%s AND q.game_id=v.gid
      AND (q.start_utc<>v.start_utc OR q.away<>v.away OR q.home<>v.home OR
           q.away_actual IS NOT NULL OR q.home_actual IS NOT NULL OR q.settled_at_utc IS NOT NULL))
AND EXISTS (SELECT 1 FROM bestbets_forecasts_by_model t
    WHERE t.season=%s AND t.game_id=v.gid AND t.start_utc=v.start_utc
      AND t.away=v.away AND t.home=v.home AND t.away_score=v.af AND t.home_score=v.hf)
AND NOT EXISTS (SELECT 1 FROM bestbets_forecasts_by_model t
    WHERE t.season=%s AND t.game_id=v.gid
      AND (t.start_utc<>v.start_utc OR t.away<>v.away OR t.home<>v.home
           OR (t.away_score IS NOT NULL AND t.away_score<>v.af)
           OR (t.home_score IS NOT NULL AND t.home_score<>v.hf)))
ON CONFLICT (season,game_id) DO NOTHING
"""


def _integer(value, low=0, high=200):
    if isinstance(value, bool):
        raise ValueError("boolean score")
    x = float(value)
    if not x.is_integer() or not low <= x <= high:
        raise ValueError("invalid score")
    return int(x)


def _identity(event, game):
    gid = str(game["game_id"])
    if str(event["id"]) != gid or not gid.isdecimal() or int(game["status_code"]) != 3:
        raise ValueError("event mismatch")
    if len(event["competitions"]) != 1:
        raise ValueError("ambiguous competition")
    c = event["competitions"][0]
    if c.get("id") and str(c["id"]) != gid:
        raise ValueError("competition mismatch")
    if pd.to_datetime(c["date"],utc=True) != pd.to_datetime(game["start_utc"],utc=True):
        raise ValueError("date mismatch")
    state = c["status"]["type"]
    if state["completed"] is not True or state["state"]!="post" or state["name"]!="STATUS_FINAL":
        raise ValueError("not a final")
    sides = {x["homeAway"]:x for x in c["competitors"]}
    if len(c["competitors"])!=2 or set(sides)!={"home","away"}:
        raise ValueError("ambiguous team sides")
    for side in ("home","away"):
        t=sides[side]
        team=t["team"]["abbreviation"]
        if ALIASES.get(team,team)!=game[side] or _integer(t["score"],55,200)!=_integer(game[side+"_score"],55,200):
            raise ValueError("final score or team mismatch")
    if _integer(game["home_score"],55,200)==_integer(game["away_score"],55,200):
        raise ValueError("tied final")
    return c,sides


def _overtime(event,game,*,scoreboard):
    """Reject inferred periods, incomplete totals, or a non-tied regulation score."""
    c,sides=_identity(event,game)
    points={}
    for side in ("away","home"):
        team=sides[side]
        arr=[]
        for n,v in enumerate(team["linescores"],1):
            if scoreboard and _integer(v["period"],1,20)!=n:
                raise ValueError("period mismatch")
            arr.append(_integer(v.get("value",v.get("displayValue")),0,75))
        if not 5<=len(arr)<=20 or sum(arr)!=_integer(team["score"],55,200):
            raise ValueError("not a complete overtime linescore")
        points[side]=arr
    a,h=points["away"],points["home"]
    if len(a)!=len(h) or a==h or any(sum(a[:n])!=sum(h[:n]) for n in range(4,len(a))):
        raise ValueError("overtime lacked a tied preceding period")
    if scoreboard and _integer(c["status"]["period"],5,20)!=len(a):
        raise ValueError("period count disagrees")
    return a,h


def _fresh(key,url,params):
    from sources import memoized_json
    payload,meta=memoized_json(key,url,params=params,ttl_seconds=60,refresh=True,request_timeout=6)
    if meta.get("stale") or meta.get("source")!="live" or not meta.get("timestamp") or not isinstance(payload,dict):
        raise ValueError("source not fresh")
    return payload


def fetch_terminal_summary(game):
    gid=str(game["game_id"])
    return _fresh("espn-terminal-summary-"+gid,ESPN_SUMMARY,{"event":gid})


def fetch_terminal_scoreboard(game):
    from sources import ESPN_SCOREBOARD
    date=pd.to_datetime(game["start_utc"],utc=True).tz_convert("America/New_York").strftime("%Y%m%d")
    return _fresh("espn-terminal-scoreboard-"+date,ESPN_SCOREBOARD,{"dates":date,"limit":100})


def classify_game(game,need_dnp,need_ot,*,fetch_summary=fetch_terminal_summary,
                  fetch_scoreboard=fetch_terminal_scoreboard):
    result={"dnp":set(),"overtime":None,"verified":False,"ot_verified":not need_ot}
    try:
        summary=fetch_summary(game)
        header=summary["header"]
        _identity(header,game)
        if need_dnp:
            evidence=classify_final_player_evidence(summary,game)
            if evidence["status"]=="verified":
                result["dnp"]={tuple(i) for i in evidence["explicit_dnp"]}
                result["verified"]=True
        else:
            result["verified"]=True
        if need_ot:
            a,h=_overtime(header,game,scoreboard=False)
            board=fetch_scoreboard(game)
            matches=[e for e in board["events"] if str(e.get("id"))==str(game["game_id"])]
            if len(matches)!=1 or _overtime(matches[0],game,scoreboard=True)!=(a,h):
                raise ValueError("scoreboard/summary conflict")
            result["overtime"]=(a,h)
            result["ot_verified"]=True
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,OSError,OverflowError,IndexError):
        pass
    return result


def _available(conn,table):
    return bool(conn.execute("""SELECT COALESCE(
      has_table_privilege(to_regclass(%s),'SELECT') AND
      has_table_privilege(to_regclass(%s),'INSERT'),FALSE)""",(table,table)).fetchone()[0])


def scan_candidates(finals,players,quarters,now,*,fetch_summary=fetch_terminal_summary,
                    fetch_scoreboard=fetch_terminal_scoreboard):
    """Network work on public identities only; duplicate finals are untrusted."""
    recent={}
    dup=set()
    for g in finals.to_dict("records"):
        try:
            gid=str(g["game_id"])
            start=pd.to_datetime(g["start_utc"],utc=True)
            if not gid.isdecimal() or not now-pd.Timedelta(hours=LOOKBACK_HOURS)<=start<=now or int(g["status_code"])!=3:
                continue
            if gid in recent:
                dup.add(gid)
            recent[gid]=g
        except (ValueError,TypeError,KeyError,OverflowError):
            continue
    ids_p={str(r[0]) for r in players}
    ids_q={str(r[0]) for r in quarters}
    ids=sorted(((ids_p|ids_q)&recent.keys())-dup,
               key=lambda i:(pd.to_datetime(recent[i]["start_utc"],utc=True),i),reverse=True)
    total=len(ids)
    ids=ids[:MAX_EVENTS]
    def classify(gid):
        return classify_game(recent[gid],gid in ids_p,gid in ids_q,
                             fetch_summary=fetch_summary,fetch_scoreboard=fetch_scoreboard)
    with ThreadPoolExecutor(max_workers=4) as pool:
        reports=dict(zip(ids,pool.map(classify,ids)))
    dnp=[]
    overtime=[]
    for gid,pid,team,start,n in players:
        gid,pid,team=str(gid),str(pid),str(team)
        r=reports.get(gid,{})
        if (pid,team) not in r.get("dnp",set()):
            continue
        game=recent[gid]
        if (not pid.isdecimal() or team not in (game["away"],game["home"]) or
            pd.to_datetime(start,utc=True)!=pd.to_datetime(game["start_utc"],utc=True)):
            continue
        dnp.append((gid,pid,team,start,int(game["away_score"]),int(game["home_score"])))
    for gid,start,away,home,n in quarters:
        gid=str(gid)
        pair=reports.get(gid,{}).get("overtime")
        if not pair:
            continue
        game=recent[gid]
        if (away!=game["away"] or home!=game["home"] or
            pd.to_datetime(start,utc=True)!=pd.to_datetime(game["start_utc"],utc=True)):
            continue
        a,h=pair
        overtime.append((gid,start,away,home,sum(a),sum(h),sum(a[:4]),len(a)-4,a,h))
    return dnp,overtime,{"events_checked":len(ids),"events_deferred":total-len(ids),
        "unverified_summary_events":sum(not r["verified"] for r in reports.values()),
        "unverified_overtime_events":sum(not r["ot_verified"] for r in reports.values())}


def record_recent_terminal_evidence(url,season,finals,*,now=None,dry_run=False,
                                    fetch_summary=fetch_terminal_summary,
                                    fetch_scoreboard=fetch_terminal_scoreboard):
    """Append verified facts only. No schema initialization, no UPDATE or DELETE."""
    fixed_clock=now is not None
    now=pd.to_datetime(now if fixed_clock else datetime.now(timezone.utc),utc=True)
    if pd.isna(now):
        raise ValueError("invalid time")
    stamp=now.to_pydatetime()
    first=(now-pd.Timedelta(hours=LOOKBACK_HOURS)).to_pydatetime()
    with connect(url) as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        dnp_ok=_available(conn,DNP)
        ot_ok=_available(conn,OT)
        players=[]
        quarters=[]
        if dnp_ok:
            existing=_existing(conn,season)
            players=[row for row in conn.execute(PENDING_SQL,(season,first,stamp,stamp)).fetchall()
                     if tuple(row[:3]) not in existing]
        if ot_ok:
            quarters=conn.execute(QUARTER_PENDING,(season,first,stamp)).fetchall()
    dnp,ot,summary=scan_candidates(finals,players,quarters,now,
            fetch_summary=fetch_summary,fetch_scoreboard=fetch_scoreboard)
    summary.update({"status":"ok" if dnp_ok and ot_ok else "schema_unavailable",
        "dnp_candidates":len(dnp),"overtime_candidates":len(ot),"dnp_inserted":0,"overtime_inserted":0})
    if dry_run or not (dnp or ot):
        return summary
    verified_at=stamp if fixed_clock else datetime.now(timezone.utc)
    with connect(url) as conn:
        if dnp:
            arrays=[list(c) for c in zip(*dnp)]
            summary["dnp_inserted"]=conn.execute(INSERT_SQL,
                (season,verified_at,*arrays,season,stamp,season)).rowcount
        for row in ot:
            summary["overtime_inserted"]+=conn.execute(QUARTER_INSERT,
                (season,verified_at,*row,season,stamp,season,season,season)).rowcount
        conn.commit()
    return summary
