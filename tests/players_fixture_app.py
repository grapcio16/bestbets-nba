"""Loopback-only test entrypoint for the actual app with isolated providers."""

from contextlib import ExitStack
from pathlib import Path
import os
import runpy
from unittest.mock import patch

import streamlit as st

import bestbets_custom_screen as app
from premium_player_stats import load_verified_player_history
from test_v12_players_spotlight import ROSTER, isolated_feeds, season_fixture

if os.environ.get("HOOPZARO_LOCAL_PLAYERS_FIXTURE") != "1":
    raise RuntimeError("This entrypoint is only for isolated browser tests.")

role = st.session_state.get("_fixture_role", st.query_params.get("fixture_role", "guest"))
if role not in {"guest", "free", "premium", "admin"}:
    raise ValueError("Invalid fixture role")
account = st.session_state.get("_fixture_account", "default")
principal = "guest" if role == "guest" else f"fixture|{role}"
if role != "guest" and account == "alternate":
    principal += "|alternate"
component = app.COMPONENT


def fixture_component(**kwargs):
    event = component(**kwargs)
    if isinstance(event, dict) and event.get("type") == "fixture_role":
        if event.get("id") != st.session_state.get("_fixture_role_event"):
            st.session_state["_fixture_role_event"] = event["id"]
            st.session_state["_fixture_role"] = event["role"]
            st.session_state["_fixture_account"] = "alternate" if event.get("account") == "alternate" else "default"
            st.rerun()
        return None
    return event


def fixture_history(player_id, name, team):
    return load_verified_player_history(player_id, name, team, app.SEASON, season_fixture)


with ExitStack() as stack:
    stack.enter_context(isolated_feeds())
    stack.enter_context(patch.multiple(
        app,
        current_role=lambda: role,
        current_principal=lambda: principal,
        premium_entitled=lambda: role in {"premium", "admin"},
        auth_context=lambda: {"role": role, "logged_in": role != "guest", "configured": False},
        premium_checkout_url=lambda: "",
        _safe_centre_live=lambda: {"free_schema": app.SCHEMA, "players": [], "games": []},
        _cached_brand=lambda: "",
        _cached_admin_tracker_snapshot=lambda _: None,
        _cached_centre_player_catalog=lambda **_: {"players": ROSTER, "coverage": {}},
        _cached_premium_player_history=fixture_history,
        COMPONENT=fixture_component,
    ))
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "app.py"), run_name="__main__")
