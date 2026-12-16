"""Fresh explicit ESPN OUT research inputs; no mutation or retrospective evidence."""
from __future__ import annotations

import re
import unicodedata
import pandas as pd

OUT_SHADOW_MODEL_ID="auto_player_form_out_v77"
MAX_REPORT_AGE_MINUTES=20
MIN_ACTIVE_ROSTER=5


def _name(value):
    s=unicodedata.normalize("NFKD",str(value or ""))
    return re.sub(r"[^a-z0-9]","", "".join(c for c in s if not unicodedata.combining(c)).lower())


def confirmed_out_names(logs,injuries,meta,game,observed_at):
    """Match only consistent explicit OUT by athlete ID, latest team and unique name.

    Returns team-specific name records safe for the existing roster function,
    plus the matched IDs. An absent/ambiguous/non-OUT record is not proof of
    availability. No exclusion is ever derived from a postgame report.
    """
    now=pd.to_datetime(observed_at,utc=True,errors="coerce")
    start=pd.to_datetime(game.get("start_utc"),utc=True,errors="coerce")
    snap=pd.to_datetime((meta or {}).get("timestamp"),utc=True,errors="coerce")
    cols={"PLAYER_ID","PLAYER_NAME","GAME_DATE","TEAM_ABBREVIATION"}
    teams={str(game.get("away")),str(game.get("home"))}
    if (pd.isna(now) or pd.isna(start) or pd.isna(snap)
        or not pd.Timedelta(minutes=15)<start-now<=pd.Timedelta(hours=6)
        or not pd.Timedelta(0)<=now-snap<=pd.Timedelta(minutes=MAX_REPORT_AGE_MINUTES)
        or (meta or {}).get("stale") is not False or (meta or {}).get("source")!="live"
        or not isinstance(injuries,pd.DataFrame) or injuries.empty
        or not {"athlete_id","team","status","player"}.issubset(injuries.columns)
        or not isinstance(logs,pd.DataFrame) or not cols.issubset(logs.columns)
        or len(teams)!=2):
        return {},set(),None
    # ID aliases may be used for display, but exclusion is refused if the same
    # normalized name identifies more than one athlete anywhere in these logs.
    logs=logs.copy()
    logs["GAME_DATE"]=pd.to_datetime(logs["GAME_DATE"],utc=True,errors="coerce")
    logs=logs[logs["GAME_DATE"]<now]
    logs=logs[logs["GAME_DATE"]<start]
    logs["_id"]=logs["PLAYER_ID"].astype(str)
    logs["_name"]=logs["PLAYER_NAME"].map(_name)
    ids_by_name=logs.groupby("_name")["_id"].agg(set).to_dict()
    # An ambiguous feed must never let row order pick an athlete.
    feed_ids = injuries["athlete_id"].fillna("").astype(str)
    feed_names = injuries["player"].fillna("").map(_name)
    feed_ids_by_name = feed_ids.groupby(feed_names).agg(set).to_dict()
    per_team={}
    ids=set()
    for pid,records in injuries.assign(_id=injuries["athlete_id"].astype(str)).groupby("_id"):
        if not re.fullmatch(r"\d{1,20}",pid):
            continue
        if {str(s).strip().lower() for s in records["status"]}!={"out"}:
            continue
        listed_teams={str(t).strip() for t in records["team"]}
        if len(listed_teams)!=1 or not listed_teams<=teams:
            continue
        team=next(iter(listed_teams))
        player_logs=logs[logs["_id"]==pid]
        if player_logs.empty:
            continue
        latest=player_logs[player_logs["GAME_DATE"]==player_logs["GAME_DATE"].max()]
        if set(latest["TEAM_ABBREVIATION"].astype(str))!={team}:
            continue
        names=set(latest["_name"])
        report_names={_name(n) for n in records["player"]}
        if (len(names)!=1 or names!=report_names):
            continue
        name=next(iter(names))
        if not name or ids_by_name.get(name) != {pid} or feed_ids_by_name.get(name) != {pid}:
            continue
        # The verified ID is converted to the name used by eligible_roster
        # only after all of the above exact identity checks.
        per_team.setdefault(team,[]).append({"player":str(latest.iloc[0]["PLAYER_NAME"]),"status":"Out"})
        ids.add(pid)
    return {t:pd.DataFrame(rows) for t,rows in per_team.items()},ids,snap
