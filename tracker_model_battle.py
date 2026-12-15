"""Prospective five-model research cohorts, separate from all existing archives."""
from __future__ import annotations

import json
import math
import os
from hashlib import sha256

import pandas as pd

PROTOCOL = "battle_v1"
MODELS = ("auto_legacy_v72", "auto_research_form_v74", "auto_context_full_v75",
          "auto_shadow_home_v76", "v8_possessions_shadow_v02")
# Non-overlapping windows; never silently relabel a missed forecast.
WINDOWS = {"T24": (18*3600,30*3600), "T6": (3*3600,6*3600),
           "T1": (15*60,90*60)}
MAX_GAMES = 4
DDL = """CREATE TABLE IF NOT EXISTS hoopzaro_model_battle_v1 (
    protocol TEXT NOT NULL, game_id TEXT NOT NULL, horizon TEXT NOT NULL,
    season TEXT NOT NULL, start_utc TIMESTAMPTZ NOT NULL,
    evidence_cutoff TIMESTAMPTZ NOT NULL, issued_at TIMESTAMPTZ NOT NULL,
    home TEXT NOT NULL, away TEXT NOT NULL, provenance JSONB NOT NULL,
    forecasts JSONB NOT NULL, missing JSONB NOT NULL,
    actual_home INTEGER, actual_away INTEGER, settled_at TIMESTAMPTZ,
    PRIMARY KEY(protocol,game_id,horizon),
    CHECK (evidence_cutoff <= issued_at),
    CHECK (issued_at < start_utc - interval '15 minutes'),
    CHECK (horizon IN ('T24','T6','T1'))
)"""


def window_at(start, now):
    start, now = pd.to_datetime(start,utc=True), pd.to_datetime(now,utc=True)
    if pd.isna(start) or pd.isna(now):
        return None
    lead = (start-now).total_seconds()
    return next((name for name,(lo,hi) in WINDOWS.items() if lo < lead <= hi),None)


def clean_forecast(home, away, home_pct, away_pct):
    h,a,p,q = map(float,(home,away,home_pct,away_pct))
    if (not all(math.isfinite(x) for x in (h,a,p,q))
            or not 60 <= h <= 180 or not 60 <= a <= 180
            or not 0 <= p <= 100 or not 0 <= q <= 100 or abs(p+q-100) > .2):
        raise ValueError("invalid model output")
    return {"home_points":h,"away_points":a,"total_points":round(h+a,3),
            "home_win_pct":p,"away_win_pct":q}


def validate_batch(forecasts, missing):
    if (set(forecasts) & set(missing)
            or set(forecasts) | set(missing) != set(MODELS)):
        raise ValueError("incomplete model accounting")
    for v in forecasts.values():
        clean_forecast(v["home_points"],v["away_points"],
                       v["home_win_pct"],v["away_win_pct"])
    return bool(forecasts)


def compare_rows(rows, *, matched_horizons=False):
    """Paired models per horizon, optionally identical games across all three."""
    rows=list(rows)
    cohort_keys=[(str(r["game_id"]),r["horizon"]) for r in rows]
    if len(set(cohort_keys)) != len(cohort_keys):
        raise ValueError("duplicate cohort")
    if matched_horizons:
        eligible={}
        for r in rows:
            if compare_rows([r]):
                eligible.setdefault(str(r["game_id"]),[]).append(r)
        common=set()
        for gid, group in eligible.items():
            if (len(group)==len(WINDOWS)
                    and {r["horizon"] for r in group}==set(WINDOWS)
                    and len({(r["actual_home"],r["actual_away"],
                              pd.Timestamp(r["start_utc"])) for r in group})==1):
                common.add(gid)
        rows=[r for gid,group in eligible.items() if gid in common for r in group]
    out = {}
    seen = set()
    for r in rows:
        key = (str(r["game_id"]),r["horizon"])
        if key in seen:
            raise ValueError("duplicate cohort")
        seen.add(key)
        if (r.get("protocol") != PROTOCOL or r["horizon"] not in WINDOWS
                or r.get("actual_home") is None or r.get("actual_away") is None
                or set(r["forecasts"]) != set(MODELS) or r.get("missing")):
            continue
        if window_at(r["start_utc"],r["issued_at"]) != r["horizon"]:
            continue
        if (window_at(r["start_utc"],r["evidence_cutoff"]) != r["horizon"]
                or pd.to_datetime(r["evidence_cutoff"],utc=True)
                > pd.to_datetime(r["issued_at"],utc=True)):
            continue
        h,a = float(r["actual_home"]),float(r["actual_away"])
        if not (55 <= h <= 200 and 55 <= a <= 200 and h != a
                and h.is_integer() and a.is_integer()):
            continue
        for model,v in r["forecasts"].items():
            f = clean_forecast(v["home_points"],v["away_points"],
                               v["home_win_pct"],v["away_win_pct"])
            x = out.setdefault((r["horizon"],model),dict(n=0,hits=0,ties=0,
                brier=0.,team_mae=0.,total_mae=0.,margin_mae=0.))
            p=f["home_win_pct"]/100
            x["n"]+=1
            x["hits"]+=int((p>.5 and h>a) or (p<.5 and h<a))
            x["ties"]+=int(p==.5)
            x["brier"]+=(p-int(h>a))**2
            x["team_mae"]+=(abs(f["home_points"]-h)+abs(f["away_points"]-a))/2
            x["total_mae"]+=abs(f["total_points"]-h-a)
            x["margin_mae"]+=abs(f["home_points"]-f["away_points"]-h+a)
    return [{"horizon":k[0],"model":k[1],"n":v["n"],"ties":v["ties"],
             "accuracy":v["hits"]/v["n"],
             **{m:v[m]/v["n"] for m in ("brier","team_mae","total_mae","margin_mae")}}
            for k,v in sorted(out.items())]


def build_forecasts(game, history, boxes, cutoff, availability):
    from simulation_engine import (completed_team_scores,legacy_matchup_means,
                                    matchup_means,simulate_game)
    from simulation_context_v75 import simulation_inputs_v75
    from simulation_shadow_v76 import shadow_home_means
    from v8_shadow.engine import predict_v8
    grouped = completed_team_scores(history)
    forecasts, missing = {}, {}

    def record(model, fn):
        try:
            forecasts[model] = fn()
        except Exception as exc:
            missing[model] = type(exc).__name__

    def sim(mean,noise=None):
        if mean is None:
            raise ValueError("insufficient evidence")
        s,_,_,_ = simulate_game(game,mean,score_noise=noise)
        return clean_forecast(s["home_points"],s["away_points"],
                              s["home_win_pct"],s["away_win_pct"])

    for model,fn in zip(MODELS[:2],(legacy_matchup_means,matchup_means)):
        record(model,lambda fn=fn:sim(fn(game["home"],game["away"],{},grouped)))
    try:
        v75=simulation_inputs_v75(history,game,availability=availability)
    except Exception as exc:
        missing.update({m:type(exc).__name__ for m in MODELS[2:4]})
    else:
        record(MODELS[2],lambda:sim(v75["means"],v75["score_noise"]))
        record(MODELS[3],lambda:sim(shadow_home_means(v75["means"]),v75["score_noise"]))

    def v8():
        s=predict_v8(boxes,game,cutoff)
        if s.get("status")!="shadow_only" or s.get("model_id")!=MODELS[4]:
            raise ValueError("V8 unavailable")
        return clean_forecast(s["mean_home"],s["mean_away"],
                              s["home_win_probability_pct"],s["away_win_probability_pct"])
    record(MODELS[4],v8)
    validate_batch(forecasts,missing)
    return forecasts,missing


def run_battle(url, schedule, finals, season, *, availability_provider=None, clock=None):
    """Only invoked by opt-in scheduled research path, not historical replay."""
    from tracker_postgres import connect
    from tracker_automation import upcoming_events
    from simulation_data_audit import verified_history
    from tracker_pregame_availability import MIN_MINUTE_COVERAGE
    from v8_shadow.storage import COLUMNS

    clock=clock or (lambda:pd.Timestamp.now(tz="UTC"))
    now=clock()
    with connect(url) as conn:
        conn.execute(DDL)
        conn.commit()
        existing=set(conn.execute("""SELECT game_id,horizon FROM hoopzaro_model_battle_v1
            WHERE protocol=%s AND season=%s""",(PROTOCOL,season)).fetchall())
    due=[]
    for g in upcoming_events(schedule,now,horizon_hours=30).to_dict("records"):
        g["game_id"]=str(g["game_id"])
        horizon=window_at(g["start_utc"],now)
        if horizon and (g["game_id"],horizon) not in existing:
            due.append((g,horizon))
    # Prioritize the window that closes first, not just earliest game.
    # This prevents near-closing T6 from being blocked by fresh T1.
    due.sort(key=lambda pair: (pd.Timestamp(pair[0]["start_utc"])
                              -pd.Timedelta(seconds=WINDOWS[pair[1]][0]),
                              pair[0]["game_id"]))
    report={"due":len(due),"budget_deferred":max(0,len(due)-MAX_GAMES),
            "saved":0,"complete":0,"partial":0,"missed_window":0,
            "no_evidence":0,"not_inserted":0}
    for g,horizon in due[:MAX_GAMES]:
        if window_at(g["start_utc"],clock()) != horizon:
            report["missed_window"]+=1
            continue
        evidence=None
        if horizon!="T24" and availability_provider is not None:
            try:
                at=clock()
                raw=availability_provider(g,verified_history(finals,at),at)
                coverage=(raw or {}).get("minute_coverage") or {}
                if (raw and raw.get("report_fresh") and
                        min(float(coverage.get("home") or 0),
                            float(coverage.get("away") or 0))>=MIN_MINUTE_COVERAGE):
                    evidence=raw
            except Exception:
                evidence=None
        cutoff=clock()
        if window_at(g["start_utc"],cutoff)!=horizon:
            report["missed_window"]+=1
            continue
        if evidence:
            injury_at=pd.to_datetime(evidence.get("snapshot_utc"),utc=True,errors="coerce")
            if pd.isna(injury_at) or not cutoff-pd.Timedelta(minutes=90)<=injury_at<=cutoff:
                evidence=None
        history=verified_history(finals,cutoff)
        # Match the conservative V8 final-result availability rule; all V7
        # variants receive the same observed scoreboard history.
        history=history[history["start_utc"]+pd.Timedelta(hours=4)<=cutoff]
        try:
            with connect(url) as conn:
                boxes=[dict(zip(COLUMNS,r)) for r in conn.execute(
                    "SELECT "+",".join(COLUMNS)+""" FROM hoopzaro_v8_boxscores
                    WHERE season=%s AND collected_utc<=%s AND start_utc<=%s
                    ORDER BY start_utc,game_id""",
                    (season,cutoff,cutoff-pd.Timedelta(hours=4))).fetchall()]
        except Exception:
            boxes=[]
        forecasts,missing=build_forecasts(g,history,boxes,cutoff,evidence)
        if not forecasts:
            report["no_evidence"]+=1
            continue
        if window_at(g["start_utc"],clock())!=horizon:
            report["missed_window"]+=1
            continue
        provenance={"history_rows":len(history),"v8_boxscores":len(boxes),
                    "history_digest":sha256(history.to_json(date_format="iso").encode()).hexdigest(),
                    "v8_digest":sha256(json.dumps(boxes,default=str,sort_keys=True).encode()).hexdigest(),
                    "injury_context":"verified" if evidence else "unavailable_or_early",
                    "injury_snapshot_utc":str(evidence.get("snapshot_utc")) if evidence else None,
                    "code_sha":os.environ.get("GITHUB_SHA","unrecorded")}
        lo,hi=WINDOWS[horizon]
        # DB clock is the actual issue time. Atomic batch, no overwriting.
        with connect(url) as conn:
            cur=conn.execute("""WITH stamp AS (SELECT clock_timestamp() AS t)
                INSERT INTO hoopzaro_model_battle_v1
                (protocol,game_id,horizon,season,start_utc,evidence_cutoff,issued_at,
                 home,away,provenance,forecasts,missing)
                SELECT %s,%s,%s,%s,%s,%s,t,%s,%s,%s::jsonb,%s::jsonb,%s::jsonb
                FROM stamp WHERE t >= %s AND
                    EXTRACT(EPOCH FROM (%s::timestamptz-t)) > %s AND
                    EXTRACT(EPOCH FROM (%s::timestamptz-t)) <= %s
                ON CONFLICT (protocol,game_id,horizon) DO NOTHING""",
                (PROTOCOL,g["game_id"],horizon,season,g["start_utc"],cutoff,
                 g["home"],g["away"],json.dumps(provenance),json.dumps(forecasts),
                 json.dumps(missing),cutoff,g["start_utc"],lo,g["start_utc"],hi))
            n=cur.rowcount
            conn.commit()
        report["saved"]+=n
        report["complete" if not missing else "partial"]+=n
        report["not_inserted"]+=int(n==0)
    return report


def settle_battle(url, finals, now):
    """Only append verified final actuals; no update to forecasts/provenance."""
    from tracker_postgres import connect
    from simulation_data_audit import verified_history
    settled=0
    history=verified_history(finals,now)
    with connect(url) as conn:
        conn.execute(DDL)
        for g in history.to_dict("records"):
            try:
                h,a=int(g["home_score"]),int(g["away_score"])
                if (h==a or h!=g["home_score"] or a!=g["away_score"]
                        or not str(g["game_id"]).isdecimal()):
                    continue
            except (ValueError,TypeError,KeyError,OverflowError):
                continue
            cur=conn.execute("""UPDATE hoopzaro_model_battle_v1
                SET actual_home=%s,actual_away=%s,settled_at=clock_timestamp()
                WHERE protocol=%s AND game_id=%s AND home=%s AND away=%s
                AND start_utc=%s AND start_utc<%s
                AND actual_home IS NULL AND actual_away IS NULL""",
                (h,a,PROTOCOL,str(g["game_id"]),g["home"],g["away"],g["start_utc"],now))
            settled+=cur.rowcount
        conn.commit()
    return settled
