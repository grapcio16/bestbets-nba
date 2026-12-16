"""Preserve original observation times. Never update existing snapshots."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import sys


def require(cond, reason):
    if not cond:
        raise ValueError(reason)


def validate(path):
    require(path.stat().st_size <= 500000 and not path.is_symlink(), "invalid archive file")
    doc = json.loads(path.read_bytes())
    gid = doc["game_id"]
    require(re.fullmatch(r"[0-9]{1,20}", gid) and gid == path.stem, "game id")
    stamp = datetime.fromisoformat(doc["collected_at"])
    start = datetime.fromisoformat(doc["start_utc"])
    require(start < stamp <= datetime.now(timezone.utc), "snapshot time")
    require(doc["source"] == "ESPN summary", "unexpected source")
    ids, totals = set(), {}
    for p in doc["players"]:
        pid, team = p["player_id"], p["team"]
        require(pid.isdecimal() and pid not in ids, "duplicate or invalid player")
        ids.add(pid)
        require(re.fullmatch("[A-Z]{2,3}", team), "team")
        if p["status"] in ("DNP", "unresolved"):
            require(p.get("minutes") is None and "pts" not in p, "absence with results")
            continue
        require(p["status"] == "played", "status")
        for field in "pts minutes fgm fga fg3m fg3a ftm fta tov reb ast".split():
            require(type(p[field]) is int and p[field] >= 0, field)
        require(p["fg3m"] <= p["fg3a"] <= p["fga"] and
                0 <= p["fgm"]-p["fg3m"] <= p["fga"]-p["fg3a"] and
                p["ftm"] <= p["fta"] and p["minutes"] <= 48, "shooting")
        require(2*p["fgm"]+p["fg3m"]+p["ftm"] == p["pts"], "scoring")
        line = totals.setdefault(team, [0]*4)
        for i,k in enumerate(("minutes","pts","fga","fta")):
            line[i] += p[k]
    require(len(totals)==2 and all(abs(v[0]-240)<=6 for v in totals.values()), "team coverage")
    doc["players"].sort(key=lambda p:p["player_id"])
    body = json.dumps(doc, sort_keys=True, separators=(",",":"))
    fingerprint = hashlib.sha256(json.dumps(doc["players"],sort_keys=True).encode()).hexdigest()
    return gid, stamp, body, fingerprint, totals


def persist(rows):
    import psycopg
    with psycopg.connect(os.environ["TRACKER_DATABASE_URL"],connect_timeout=10) as db:
        db.execute("SET LOCAL statement_timeout = '30s'")
        db.execute("""CREATE TABLE IF NOT EXISTS public.hoopzaro_research_player_snapshots (
            game_id text NOT NULL, collected_at timestamptz NOT NULL,
            roster_sha256 text NOT NULL, payload jsonb NOT NULL,
            archived_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(game_id,collected_at),
            CHECK (payload->>'game_id'=game_id)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS public.hoopzaro_research_player_review (
            game_id text NOT NULL, collected_at timestamptz NOT NULL,
            payload jsonb NOT NULL, reference_totals jsonb NOT NULL,
            PRIMARY KEY(game_id,collected_at)
        )""")
        inserted = 0
        for gid, stamp, body, fingerprint, totals in rows:
            game = db.execute("""SELECT home,home_score,home_fga,home_fta,away,away_score,away_fga,away_fta
                FROM public.hoopzaro_v8_boxscores WHERE game_id=%s AND season=%s
                AND start_utc=%s""",(gid,json.loads(body)["season"],json.loads(body)["start_utc"])).fetchone()
            require(game and set(totals)=={game[0],game[4]}, "team identity "+gid)
            reference = {game[i]:list(game[i+1:i+4]) for i in (0,4)}
            if any(totals[k][1:]!=v for k,v in reference.items()):
                db.execute("""INSERT INTO public.hoopzaro_research_player_review
                    (game_id,collected_at,payload,reference_totals) VALUES (%s,%s,%s::jsonb,%s::jsonb)
                    ON CONFLICT DO NOTHING""",(gid,stamp,body,json.dumps(reference)))
                print("::warning::Excluded from training, team total mismatch "+gid)
                continue
            saved = db.execute("""INSERT INTO public.hoopzaro_research_player_snapshots
                (game_id,collected_at,roster_sha256,payload) VALUES (%s,%s,%s,%s::jsonb)
                ON CONFLICT DO NOTHING""",(gid,stamp,fingerprint,body)).rowcount
            if not saved:
                require(db.execute("""SELECT payload=%s::jsonb FROM public.hoopzaro_research_player_snapshots
                    WHERE game_id=%s AND collected_at=%s""",(body,gid,stamp)).fetchone()==(True,), "snapshot conflict")
            inserted += saved
    print("Inserted",inserted)


if __name__=="__main__":
    rows = [validate(p) for p in sorted(Path("inputs").glob("*/*.json"))]
    require(rows, "empty archive")
    games = {}
    for gid, stamp, body, fingerprint, totals in rows:
        games.setdefault(gid,set()).add(fingerprint)
    print("Snapshots",len(rows),"games",len(games),"changed",sum(len(v)>1 for v in games.values()),flush=True)
    if sys.argv[1:]==["--save"]:
        persist(rows)
