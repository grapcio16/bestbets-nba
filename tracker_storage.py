"""Single storage interface: opt-in durable PostgreSQL or local ephemeral SQLite.

The choice is explicit and visible. Credentials are only read from server-side
environment/Streamlit Secrets, never shown, exported or logged.
"""
from __future__ import annotations

import os
from pathlib import Path


def tracker_database_url():
    url=os.environ.get("TRACKER_DATABASE_URL","").strip()
    if url:
        return url
    try:
        import streamlit as st
        return str(st.secrets.get("TRACKER_DATABASE_URL","")).strip()
    except (FileNotFoundError,KeyError,AttributeError,RuntimeError):
        return ""


def local_path():
    return Path(__file__).resolve().parent/"data"/"pregame_forecasts.sqlite3"


def tracker_backend():
    url=tracker_database_url()
    return {"remote":bool(url),"url":url,"label":(
        "PostgreSQL — trwałe przechowywanie prognoz"
        if url else "SQLite — lokalne, nietrwałe na Streamlit Cloud")}


def save(summaries,season,config=None):
    cfg=config or tracker_backend()
    if cfg["remote"]:
        from tracker_postgres import remote_store
        return remote_store(cfg["url"],season,summaries)
    from performance_tracker import store_forecasts
    return store_forecasts(local_path(),season,summaries)


def settle(games,config=None):
    cfg=config or tracker_backend()
    if cfg["remote"]:
        from tracker_postgres import remote_settle
        return remote_settle(cfg["url"],games)
    from performance_tracker import settle_forecasts
    return settle_forecasts(local_path(),games)


def read(season=None,config=None):
    cfg=config or tracker_backend()
    if cfg["remote"]:
        from tracker_postgres import remote_read
        return remote_read(cfg["url"],season)
    from performance_tracker import read_forecasts
    return read_forecasts(local_path(),season)


def save_players(summaries,season,config=None):
    """Automated player auditing requires the same durable PostgreSQL store."""
    cfg=config or tracker_backend()
    if not cfg["remote"]:
        raise RuntimeError("Archiwum zawodników wymaga trwałego PostgreSQL")
    from tracker_postgres import remote_store_players
    return remote_store_players(cfg["url"],season,summaries)


def settle_players(completed,config=None,*,use_retry_queue=False):
    cfg=config or tracker_backend()
    if not cfg["remote"]:
        raise RuntimeError("Rozliczanie zawodników wymaga trwałego PostgreSQL")
    if use_retry_queue:
        from tracker_player_retry import settle_players_bounded
        return settle_players_bounded(cfg["url"],completed)
    from tracker_postgres import remote_settle_players
    return remote_settle_players(cfg["url"],completed)


def read_players(season=None,config=None):
    cfg=config or tracker_backend()
    if not cfg["remote"]:
        raise RuntimeError("Raport zawodników wymaga trwałego PostgreSQL")
    from tracker_postgres import remote_read_players
    return remote_read_players(cfg["url"],season)


def record_tracker_run(summary,config=None):
    cfg=config or tracker_backend()
    if not cfg["remote"]:
        raise RuntimeError("Monitoring trackera wymaga trwałego PostgreSQL")
    from tracker_postgres import remote_record_tracker_run
    return remote_record_tracker_run(cfg["url"],summary)


def tracker_status(season,config=None):
    cfg=config or tracker_backend()
    if not cfg["remote"]:
        raise RuntimeError("Monitoring trackera wymaga trwałego PostgreSQL")
    from tracker_postgres import remote_tracker_status
    return remote_tracker_status(cfg["url"],season)


def save_quarters(forecasts, season, config=None):
    """Quarter shadow predictions require durable append-only storage."""
    cfg = config or tracker_backend()
    if not cfg["remote"]:
        raise RuntimeError("Archiwum prognoz kwart wymaga PostgreSQL")
    from tracker_postgres import remote_store_quarters
    return remote_store_quarters(cfg["url"], season, forecasts)


def settle_quarters(completed, config=None):
    cfg = config or tracker_backend()
    if not cfg["remote"]:
        raise RuntimeError("Rozliczanie kwart wymaga PostgreSQL")
    from tracker_postgres import remote_settle_quarters
    return remote_settle_quarters(cfg["url"], completed)


def read_quarters(season=None, config=None):
    cfg = config or tracker_backend()
    if not cfg["remote"]:
        raise RuntimeError("Raport kwart wymaga PostgreSQL")
    from tracker_postgres import remote_read_quarters
    return remote_read_quarters(cfg["url"], season)
