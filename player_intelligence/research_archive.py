"""Disposable local SQLite archive for research forecasts, never production Neon."""
from hashlib import sha256
import json
import re
import sqlite3
import pandas as pd

from player_intelligence.lineup_scenarios import EMPIRICAL_MODEL_ID, MODEL_ID, SCENARIO_FIELDS
from player_intelligence.nba_boxscore import TEAMS, _game_id
from player_intelligence.pregame_snapshot import snapshot_digest
from player_intelligence.rotation import LEAD, _time

SCHEMA = """
CREATE TABLE IF NOT EXISTS player_research_forecast (
  model_id TEXT NOT NULL,
  game_id TEXT NOT NULL,
  team TEXT NOT NULL,
  scenario_id TEXT NOT NULL,
  issued_at TEXT NOT NULL,
  record_sha256 TEXT NOT NULL,
  payload TEXT NOT NULL,
  PRIMARY KEY(model_id, game_id, team)
);
CREATE TRIGGER IF NOT EXISTS player_research_no_update
BEFORE UPDATE ON player_research_forecast
BEGIN SELECT RAISE(ABORT, 'immutable forecast'); END;
CREATE TRIGGER IF NOT EXISTS player_research_no_delete
BEFORE DELETE ON player_research_forecast
BEGIN SELECT RAISE(ABORT, 'immutable forecast'); END;
"""

LINEUP_SCHEMA = """
CREATE TABLE IF NOT EXISTS player_lineup_forecast (
  model_id TEXT NOT NULL,
  game_id TEXT NOT NULL,
  start_utc TEXT NOT NULL,
  cutoff_utc TEXT NOT NULL,
  variant_sha256 TEXT NOT NULL,
  record_sha256 TEXT NOT NULL,
  payload TEXT NOT NULL,
  PRIMARY KEY(model_id, game_id, start_utc, cutoff_utc, variant_sha256)
);
CREATE TRIGGER IF NOT EXISTS player_lineup_no_update
BEFORE UPDATE ON player_lineup_forecast
BEGIN SELECT RAISE(ABORT, 'immutable lineup forecast'); END;
CREATE TRIGGER IF NOT EXISTS player_lineup_no_delete
BEFORE DELETE ON player_lineup_forecast
BEGIN SELECT RAISE(ABORT, 'immutable lineup forecast'); END;
"""

LINEUP_KEY = "model_id=? AND game_id=? AND start_utc=? AND cutoff_utc=? AND variant_sha256=?"


def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def _lineup_identity(plan):
    if plan.get("status") != "shadow_conditional" or plan.get("model_id") not in (MODEL_ID, EMPIRICAL_MODEL_ID):
        raise ValueError("successful research lineup projection required")
    manifest = {field: plan[field] for field in SCENARIO_FIELDS}
    if snapshot_digest(manifest) != plan.get("scenario_sha256") or not all(
        re.fullmatch(r"[a-f0-9]{64}", str(plan[field]))
        for field in ("snapshot_sha256", "evidence_sha256", "lineup_evidence_sha256")
    ):
        raise ValueError("lineup scenario integrity mismatch")
    if snapshot_digest({k: v for k, v in plan.items() if k != "plan_sha256"}) != plan.get("plan_sha256"):
        raise ValueError("lineup projection integrity mismatch")
    game = plan["game"]
    teams = {game["home"], game["away"]}
    gid = game["game_id"]
    if (len(teams) != 2 or not teams <= TEAMS or set(plan["teams"]) != teams
            or plan["report_states"] != dict.fromkeys(teams, "submitted") or not gid.startswith("nba:")):
        raise ValueError("lineup forecast fixture or report mismatch")
    _game_id(gid.removeprefix("nba:"))
    cutoff, tip = _time(plan["asof"]), _time(game["start_utc"])
    if cutoff + LEAD >= tip:
        raise ValueError("lineup cutoff outside pregame window")
    variant = {key: sorted(set(plan["assumptions"][key])) for key in ("active_ids", "out_ids")}
    if variant != plan["assumptions"] or set(variant["active_ids"]) & set(variant["out_ids"]):
        raise ValueError("noncanonical lineup scenario assumptions")
    return plan["model_id"], gid, tip.isoformat(), cutoff.isoformat(), snapshot_digest(variant)


def lineup_forecast_envelope(plan, *, issued_at, mode="prospective"):
    """Seal one complete two-team scenario with an explicit issuance clock."""
    if mode not in ("prospective", "captured_replay"):
        raise ValueError("invalid forecast evidence mode")
    _, _, start, asof, _ = _lineup_identity(plan)
    issued = _time(issued_at)
    if not _time(asof) <= issued < _time(start) - LEAD:
        raise ValueError("forecast issuance outside pregame window")
    payload = {"evidence_mode": mode, "issued_at": issued.isoformat(), "plan": plan}
    body = _canonical(payload)
    return {**json.loads(body), "record_sha256": sha256(body.encode()).hexdigest()}


class ResearchArchive:
    """Explicit local path or :memory:, with separate immutable research datasets.

    This archive uses local SQLite and has no production or settlement connector.
    Clock injection is for isolated tests; live archive time is current UTC.
    """
    def __init__(self,path=":memory:",*,clock=None):
        if not isinstance(path,str) or not path or "://" in path or path.startswith("file:"):
            raise ValueError("local SQLite file only")
        self.db=sqlite3.connect(path)
        self.db.execute("PRAGMA recursive_triggers = ON")
        self.db.executescript(SCHEMA)
        self.clock=clock or (lambda:pd.Timestamp.now(tz="UTC"))

    def close(self):
        self.db.close()

    def append_batch(self,records):
        records=list(records)
        now=_time(self.clock())
        prepared=[]
        keys=set()
        for record in records:
            payload=dict(record)
            digest=payload.pop("record_sha256",None)
            if digest!=sha256(_canonical(payload).encode()).hexdigest():
                raise ValueError("record integrity mismatch")
            if payload.get("evidence_mode")!="prospective":
                raise ValueError("only prospective forecasts may be archived")
            p=payload["projection"]
            issued,tip,model_clock=(_time(payload["issued_at"]),_time(payload["start_utc"]),_time(p["asof"]))
            if not model_clock<=issued<=now<tip-LEAD or now-issued>pd.Timedelta(minutes=2):
                raise ValueError("expired or backdated archive")
            if p.get("status")!="shadow_conditional":
                raise ValueError("unresolved projection cannot be archived")
            key=(p["model_id"],p["game_id"],p["team"])
            if any(not isinstance(k,str) or not k for k in key) or key in keys:
                raise ValueError("duplicate or invalid batch identity")
            keys.add(key)
            scenario=payload["scenario_id"]
            if not isinstance(scenario,str) or not scenario:
                raise ValueError("scenario identity required")
            prepared.append((*key,scenario,issued.isoformat(),digest,_canonical(record)))
        inserted=0
        # Check real clock again inside the transaction, before each insert.
        with self.db:
            for row,record in zip(prepared,records):
                current=_time(self.clock())
                if not _time(record["issued_at"])<=current<_time(record["start_utc"])-LEAD or current-_time(record["issued_at"])>pd.Timedelta(minutes=2):
                    raise ValueError("archive deadline passed during batch")
                cur=self.db.execute(
                    "INSERT INTO player_research_forecast VALUES (?,?,?,?,?,?,?) ON CONFLICT(model_id,game_id,team) DO NOTHING",row)
                inserted+=cur.rowcount
        return inserted

    def records(self):
        result=[]
        for digest,payload in self.db.execute(
                "SELECT record_sha256,payload FROM player_research_forecast ORDER BY game_id,team,model_id"):
            r=json.loads(payload)
            body=dict(r)
            if body.pop("record_sha256",None)!=digest or sha256(_canonical(body).encode()).hexdigest()!=digest:
                raise ValueError("stored record integrity mismatch")
            result.append(r)
        return result

    def append_lineup_batch(self, records):
        """Add a complete prospective batch or roll it back on clashing evidence."""
        now = _time(self.clock())
        prepared = []
        keys = set()
        for record in records:
            record = dict(record)
            digest = record.pop("record_sha256", None)
            body = _canonical(record)
            if digest != sha256(body.encode()).hexdigest():
                raise ValueError("lineup record integrity mismatch")
            if record.get("evidence_mode") != "prospective":
                raise ValueError("only prospective forecasts may be archived")
            key = _lineup_identity(record["plan"])
            tip, cutoff, issued = (_time(key[2]), _time(key[3]), _time(record["issued_at"]))
            if not cutoff <= issued <= now < tip - LEAD or now - issued > pd.Timedelta(minutes=2):
                raise ValueError("expired or backdated archive")
            if key in keys:
                raise ValueError("duplicate lineup forecast identity in batch")
            keys.add(key)
            prepared.append((key, tip, issued, digest, _canonical({**record, "record_sha256": digest})))

        if not prepared:
            return 0
        self.db.executescript(LINEUP_SCHEMA)
        inserted = 0
        with self.db:
            for key, tip, issued, digest, payload in prepared:
                current = _time(self.clock())
                if not issued <= current < tip - LEAD or current - issued > pd.Timedelta(minutes=2):
                    raise ValueError("archive deadline passed during batch")
                cur = self.db.execute(
                    "INSERT INTO player_lineup_forecast VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                    (*key, digest, payload),
                )
                if cur.rowcount == 0:
                    stored = self.db.execute(
                        "SELECT record_sha256 FROM player_lineup_forecast WHERE " + LINEUP_KEY, key
                    ).fetchone()
                    if stored != (digest,):
                        raise ValueError("lineup variant at cutoff already archived with different evidence")
                inserted += cur.rowcount
            # A SQLite lock can delay the final write after the preceding check.
            committed_at = _time(self.clock())
            if any(not issued <= committed_at < tip - LEAD or committed_at - issued > pd.Timedelta(minutes=2)
                   for _, tip, issued, _, _ in prepared):
                raise ValueError("archive deadline passed during batch")
        return inserted

    def lineup_records(self):
        """Read the isolated multi-cutoff dataset without creating an archive table."""
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='player_lineup_forecast'").fetchone():
            return []
        result = []
        rows = self.db.execute("SELECT * FROM player_lineup_forecast ORDER BY game_id, start_utc, cutoff_utc, model_id, variant_sha256")
        for *key, digest, payload in rows:
            record = json.loads(payload)
            verified = lineup_forecast_envelope(record["plan"], issued_at=record["issued_at"], mode=record["evidence_mode"])
            if (verified != record or digest != verified["record_sha256"]
                    or tuple(key) != _lineup_identity(record["plan"]) or record["evidence_mode"] != "prospective"):
                raise ValueError("stored lineup record integrity mismatch")
            result.append(record)
        return result
