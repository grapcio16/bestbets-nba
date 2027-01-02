"""BestBets v10 — custom pixel-coordinated Player Props frontend.

The only new public shell is HTML/CSS/JS in a Streamlit v1 component.
All player facts are calculated on the server using the established
ESPN/NBA game-log pipeline. No fake game, odds, grade or rank.
"""
from __future__ import annotations

from base64 import b64encode
from pathlib import Path
from math import isfinite
from typing import Any
import uuid
import time

import pandas as pd
import streamlit as st

from teams import TEAM_FULL
from bestbets_free_analyses import SCHEMA, photo_policy, select_leader
from bestbets_simulations_canvas import (premium_entitled, simulation_for_entitled_user,
                                         scenario_for_entitled_user,
                                         player_minutes_scenario_for_entitled_user,
                                         backtest_for_entitled_user)
from access_control import (auth_configured, auth_context, current_principal,
                            current_role, login_provider)
from props_matchup import context as matchup_context
from props_quota import QuotaUnavailable, QuotaUsed, configured_quota, warsaw_day
from streamlit.components.v1 import declare_component
from desktop_assets import component_path

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "bestbets_reference_frontend"
COMPONENT = declare_component("bestbets_reference_canvas_v10", path=component_path(FRONTEND))
SEASON = "2026-27"


@st.cache_data(ttl=100, show_spinner=False)
def _cached_centre_live() -> dict:
    """Share fresh public scoreboard data between sessions, no secrets."""
    from bestbets_centre_live import get_centre_live_data
    return get_centre_live_data()


@st.cache_data(ttl=600, max_entries=2, show_spinner=False)
def _cached_admin_tracker_snapshot(season: str) -> dict:
    """Small read-only summary of pregame forecasts already settled in Neon.

    Unlike the expensive on-demand walk-forward report, this only scores
    forecasts frozen BEFORE tipoff. It never recalculates NBA models or
    serializes the underlying private tracker rows into the browser.
    """
    from tracker_storage import tracker_database_url
    url = tracker_database_url()
    if not url:
        return {"status": "setup_required", "season": season, "models": {}}
    try:
        import pandas as pd
        from psycopg.rows import dict_row
        from tracker_postgres import connect
        from admin_model_performance import build_model_report

        with connect(url) as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("""
                    SELECT game_id, model_id, season, forecast_time_utc,
                           start_utc, away, home, away_points, home_points,
                           away_win_pct, home_win_pct, total_points, source,
                           warning, away_score, home_score, settled_at_utc
                      FROM bestbets_forecasts_by_model
                     WHERE season = %s
                       AND home_score IS NOT NULL
                       AND away_score IS NOT NULL
                """, (season,))
                rows = cur.fetchall()
        if not rows:
            return {"status": "no_results", "season": season, "models": {}}
        report = build_model_report(pd.DataFrame.from_records(rows), season=season)
        if report.get("error"):
            return {"status": "invalid_archive", "season": season, "models": {}}
        model_map = {
            "auto_legacy_v72": "legacy_v72",
            "auto_research_form_v74": "research_form_v74",
            "auto_context_full_v75": "research_context_v75",
        }
        models = {}
        for row in report.get("models", []):
            key = model_map.get(row.get("id"))
            metrics = row.get("metrics") or {}
            count = metrics.get("games")
            accuracy = metrics.get("winner_accuracy")
            if (not key or not isinstance(count, int) or count <= 0
                    or count > 1500 or not isinstance(accuracy, (int, float))
                    or not 0 <= float(accuracy) <= 1):
                continue
            models[key] = {
                "games": count,
                "winner_accuracy_pct": round(float(accuracy) * 100, 2),
                "total_mae": metrics.get("total_mae"),
                "label": str(row.get("label", ""))[:80],
            }
        return {"status": "ready" if models else "no_results",
                "season": season, "models": models,
                "as_of_utc": report.get("as_of_utc")}
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(
            "Tracker snapshot unavailable: %s", type(exc).__name__)
        return {"status": "connection_issue", "season": season, "models": {}}


@st.cache_data(ttl=120, show_spinner=False)
def _cached_free_details(leader: dict) -> dict:
    from bestbets_free_analyses import get_free_leader_boxscore
    return get_free_leader_boxscore(leader)


@st.cache_data(ttl=120, max_entries=24, show_spinner=False)
def _cached_free_leader_lines(leaders: tuple) -> dict:
    from bestbets_free_analyses import load_free_leader_lines

    return load_free_leader_lines(leaders)


@st.cache_data(ttl=900, show_spinner=False)
def _cached_centre_day(day: str) -> dict:
    from bestbets_centre_live import get_centre_day_data
    return get_centre_day_data(day)


@st.cache_data(ttl=45, show_spinner=False)
def _cached_schedule_details_live(game_id: str, away: str, home: str) -> dict:
    from bestbets_schedule_details import load_game_details
    return load_game_details(game_id, away, home, "live")


@st.cache_data(ttl=3600, show_spinner=False)
def _cached_schedule_details_final(game_id: str, away: str, home: str) -> dict:
    from bestbets_schedule_details import load_game_details
    return load_game_details(game_id, away, home, "final")


@st.cache_data(ttl=600, show_spinner=False)
def _cached_schedule_history_pregame(game_id: str, away: str, home: str, start: str) -> dict:
    from bestbets_schedule_details import load_scheduled_game_history
    return load_scheduled_game_history(game_id, away, home, start)


def _safe_centre_live() -> dict:
    """Always give the frontend a complete status, even on backend failures."""
    try:
        snapshot = _cached_centre_live()
        if isinstance(snapshot, dict) and "games" in snapshot and "ticker" in snapshot:
            return snapshot
    except Exception as exc:
        # Log a controlled exception TYPE only; never leak API URLs, tokens
        # or raw exception messages into the public dashboard.
        import logging
        logging.getLogger(__name__).warning(
            "Centrum source failed: %s", type(exc).__name__
        )
    return {
        "games": [], "all_games": [], "ticker": [], "finals": [],
        "injury_watch": {"rows": [], "available": False, "stale": False, "as_of": "", "source": "ESPN"},
        "free_schema": SCHEMA, "free_leaders": [], "free_leader_day": "",
        "form": [], "form_options": [
            {"team": code, "name": name, "logo": "", "wins": 0, "losses": 0, "sample": 0}
            for code, name in sorted(TEAM_FULL.items(), key=lambda pair: pair[1])
        ], "players": [], "source": "NBA / ESPN",
        "as_of": "", "fetched_at": "", "coverage": "",
        "error": "Nie udało się pobrać danych. Spróbuj odświeżyć Centrum."
    }


def _plain(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return "" if text.lower() in ("nan", "none", "null", "<na>") else text


def _number(value: Any) -> float | None:
    try:
        num = float(value)
        return round(num, 3) if isfinite(num) else None
    except (ValueError, TypeError, OverflowError):
        return None


def _verified_venue(matchup: Any) -> str:
    """Derive H/A only from a provider-reported matchup, never from a guess."""
    import re

    value = _plain(matchup)
    if re.search(r"\s@\s", value):
        return "A"
    if re.search(r"\svs\.?\s", value, flags=re.IGNORECASE):
        return "H"
    return ""


def _brand_image() -> str:
    file = ROOT / "assets" / "hoopzaro.svg"
    if not file.is_file():
        return ""
    return "data:image/svg+xml;base64," + b64encode(file.read_bytes()).decode("ascii")


@st.cache_data(ttl=3600, show_spinner=False)
def _cached_brand() -> str:
    return _brand_image()

@st.cache_data(ttl=3600, max_entries=1, show_spinner=False)
def _cached_centre_player_catalog():
    return _load_centre_player_catalog(False)


@st.cache_data(ttl=180, max_entries=1, show_spinner=False)
def _refresh_centre_player_catalog():
    # Coalesce simultaneous manual refreshes, but never reuse a forced
    # response beyond the three-minute admission interval.
    result = _load_centre_player_catalog(True)
    _cached_centre_player_catalog.clear()
    return result


def _load_centre_player_catalog(force_refresh: bool):
    """Load all ESPN team rosters only on explicit player-picker request."""
    from datetime import datetime, timezone
    from global_player_catalog import build_global_catalog

    table, coverage = build_global_catalog(refresh_all=force_refresh)
    players = []
    for row in table.to_dict("records"):
        pid = str(row.get("PLAYER_ID") or "")
        name = str(row.get("PLAYER_NAME") or "").strip()
        team = str(row.get("TEAM_ABBREVIATION") or "")
        if pid.isdigit() and name and team in TEAM_FULL:
            position = str(row.get("POSITION") or "").strip().upper()
            if position not in {"PG", "SG", "SF", "PF", "C", "G", "F", "G-F", "F-G", "F-C", "C-F"}:
                position = ""
            players.append({"id": pid, "name": name[:90], "team": team, "position": position})
    return {"players": players, "coverage": {**coverage,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "photo_license_enabled": photo_policy()}}


@st.cache_data(ttl=300, max_entries=512, show_spinner=False)
def _cached_centre_watch_history(player_id: str, name: str, team: str):
    from espn_player_data import detailed_espn_gamelog
    return detailed_espn_gamelog(player_id, name, team, SEASON)


@st.cache_data(ttl=120, max_entries=2, show_spinner=False)
def _cached_team_recent_results() -> dict:
    from bestbets_team_recent import load_team_recent_results
    return load_team_recent_results()


@st.cache_data(ttl=1200, max_entries=32, show_spinner=False)
def _schedule_form_on(day: str) -> dict:
    """Reuse the verified league-wide scoreboards at the selected Warsaw cutoff."""
    from bestbets_team_recent import load_team_recent_results
    midnight = (pd.Timestamp(day) + pd.Timedelta(days=1)).tz_localize("Europe/Warsaw")
    return load_team_recent_results(now=midnight.to_pydatetime())


@st.cache_data(ttl=3*3600, max_entries=512, show_spinner=False)
def _cached_premium_player_history(player_id: str, name: str, team: str) -> dict:
    """Fetch a verified athlete's season, with a bounded real-boxscore fallback.

    Only called for server-verified roster athletes after Premium entitlement
    is confirmed. ESPN's season gamelog includes each completed appearance;
    request-size and concurrency are bounded by the caller.
    """
    from premium_player_stats import load_verified_player_history

    return load_verified_player_history(player_id, name, team, SEASON)


@st.cache_data(ttl=3600, max_entries=2, show_spinner=False)
def _cached_premium_team_analytics() -> dict:
    """Use ESPN results and try bounded, official NBA Advanced on Premium demand.

    NBA Stats can reject cloud hosts. A failed request never blocks historical
    scores from being shown or fabricates possessions-based ratings.
    """
    from bestbets_simulations_canvas import _advanced_from_verified_cache, _history_for_simulations
    from premium_team_stats import build_team_analytics, load_verified_advanced
    from sources import extended_set

    games, warning = _history_for_simulations(SEASON)
    advanced = load_verified_advanced(SEASON, _advanced_from_verified_cache, extended_set)
    report = build_team_analytics(games, advanced)
    if warning:
        report["notice"] = "Niektóre wyniki ESPN są tymczasowo niedostępne."
    return report


@st.cache_data(ttl=30*60, max_entries=30, show_spinner=False)
def _cached_premium_team_boxscore_rating(team_code: str) -> dict | None:
    """Fetch final ESPN team boxscores only for a requested Premium team.

    This path is used when the official NBA Stats Advanced feed is unavailable.
    It uses observed possessions inputs, not points-per-game as a substitute.
    """
    from bestbets_simulations_canvas import _history_for_simulations
    from premium_team_stats import estimate_team_ratings_from_boxscores
    from sources import memoized_json

    # ESPN summary event IDs are already provided by the season scoreboard.
    from espn_player_data import ESPN_SUMMARY

    games, _ = _history_for_simulations(SEASON)

    def fetch(game: dict) -> dict:
        event = str(game["game_id"])
        payload, meta = memoized_json(
            "espn-final-summary-" + event, ESPN_SUMMARY,
            params={"event": event}, ttl_seconds=100*86400,
            request_timeout=6,
        )
        if meta.get("stale"):
            raise RuntimeError("Nieaktualny boxscore ESPN")
        return payload

    return estimate_team_ratings_from_boxscores(team_code, games, fetch)



def props_context(team, season):
    fixture = matchup_context(team, season)
    points = fixture["allowed"].get("PTS", {})
    return {**fixture, "defense": points.get("avg"), "defense_recent": points.get("l10")}


def _research(query: str, expected_player_id: str = "") -> dict:
    """Run the existing strict athlete resolver and verified season analysis."""
    from core import norm_name, normalize_logs
    from mvp_app import get_logs, get_schedule
    from mvp_prop_ui import _match_proposals, _run_research
    from prop_search import parse_prop_batch
    from screenshot_ui import _safe_catalog
    from season_props import clean_player_season

    parsed, errors = parse_prop_batch(query.strip(), max_items=1)
    if errors:
        raise ValueError("; ".join(str(error) for error in errors)[:240])
    if len(parsed) != 1:
        raise ValueError("Wpisz jedno zdarzenie: imię i nazwisko, OVER/UNDER, linia oraz rynek.")
    catalog, coverage = _safe_catalog(0)
    if catalog is None or catalog.empty:
        raise ValueError("Nie udało się pobrać aktualnego katalogu zawodników NBA.")
    if expected_player_id:
        if not expected_player_id.isascii() or not expected_player_id.isdecimal() or len(expected_player_id) > 20:
            raise ValueError("Niepoprawny identyfikator zawodnika.")
        catalog = catalog.loc[catalog["PLAYER_ID"].astype(str) == expected_player_id]
    proposals = _match_proposals(parsed, catalog)
    if proposals.empty:
        raise ValueError("Nie znaleziono zawodnika.")
    quality = _plain(proposals.iloc[0].get("Dopasowanie"))
    if quality != "exact":
        raise ValueError(
            "Wpisz pełne imię i nazwisko zawodnika zgodne z katalogiem NBA. "
            "Nie analizujemy niepotwierdzonych dopasowań."
        )

    def get_normalized_logs():
        logs, meta = get_logs(SEASON, 0)
        return normalize_logs(logs), meta

    today = pd.Timestamp.now(tz="Europe/Warsaw").date()
    table, histories, fixtures, notices = _run_research(
        proposals, SEASON, 0, today, "Europe/Warsaw",
        get_schedule, get_normalized_logs
    )
    if table is None or table.empty:
        raise ValueError("Źródło NBA nie zwróciło potwierdzonej analizy.")
    row = table.iloc[0]
    if pd.isna(row.get("Występy sezon")):
        raise ValueError(
            "Brak pełnej zweryfikowanej historii sezonu dla tego zawodnika."
        )
    name = _plain(row.get("Zawodnik"))
    team = _plain(proposals.iloc[0].get("_team")) or _plain(row.get("Drużyna"))
    player_id = _plain(row.get("_espn_id"))
    if expected_player_id and player_id != expected_player_id:
        raise ValueError("Źródło nie potwierdziło tożsamości wybranego zawodnika.")
    raw = histories.get(norm_name(name))
    event = fixtures.get(team)
    asof = (
        event["start_utc"]
        if isinstance(event, dict) and not event.get("ambiguous") and event.get("start_utc") is not None
        else pd.Timestamp.now(tz="UTC")
    )
    games = clean_player_season(raw, name, SEASON, asof, player_id or None)
    if games.empty:
        raise ValueError("Brak potwierdzonych występów do wyświetlenia.")
    records = []
    for _, match in games.iterrows():
        stamp = pd.to_datetime(match.get("GAME_DATE"), utc=True, errors="coerce")
        if pd.isna(stamp):
            continue
        records.append({
            "date": stamp.strftime("%Y-%m-%d"),
            "matchup": _plain(match.get("MATCHUP")),
            "venue": _verified_venue(match.get("MATCHUP")),
            "PTS": _number(match.get("PTS")),
            "REB": _number(match.get("REB")),
            "AST": _number(match.get("AST")),
            "FG3M": _number(match.get("FG3M")),
            "FG3A": _number(match.get("FG3A")),
            "MIN": _number(match.get("MIN")),
            "PRA": _number(match.get("PRA")),
        })
    if not records:
        raise ValueError("Źródło nie zwróciło użytecznych wyników meczów.")
    market = _plain(row.get("Rynek")) or "PTS"
    if market not in ("PTS", "REB", "AST", "FG3M", "PRA"):
        market = "PTS"
    line = _number(row.get("Linia"))
    if line is None or line < 0 or line > 150:
        raise ValueError("Niepoprawna linia w analizowanym zdarzeniu.")
    side = _plain(row.get("Wybór")).upper()
    if side not in ("OVER", "UNDER"):
        side = "OVER"
    return {
        "name": name,
        "id": player_id,
        "team": team,
        "position": _plain(row.get("Pozycja")),
        **props_context(team, SEASON),
        "photo": "",
        "season": SEASON,
        "market": market,
        "line": line,
        "side": side,
        "games": records,
        "source": _plain(row.get("Źródło statystyk")) or "NBA / ESPN",
        "notices": [str(x)[:150] for x in notices[:3]] if notices else [],
    }


def main() -> None:
    from team_logos import team_logo_catalog

    st.markdown(
        """<style>
        [data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"],
        [data-testid="stHeader"],[data-testid="stToolbar"],
        [data-testid="stDecoration"],footer{display:none!important}
        [data-testid="stAppViewContainer"],[data-testid="stMain"]{
            background:#020713!important;min-height:100vh!important
        }
        [data-testid="stMainBlockContainer"],.block-container{
            max-width:100%!important;width:100%!important;
            padding:0!important;margin:0!important
        }
        [data-testid="stMain"] [data-testid="stVerticalBlock"]{gap:0!important}
        [data-testid="stMain"] iframe{
            display:block!important;border:0!important;
            width:100%!important;background:#020713!important;
            /* Desktop: viewport-height iframe so the right content region
               can scroll independently from the left navigation. */
            height:calc(100vh - 4px)!important;
            height:calc(100dvh - 4px)!important;
            min-height:0!important;
        }
        /* Retain the previous mobile sizing and touch-scroll behavior. */
        @media (max-width:767px){
            [data-testid="stMain"] iframe{
                height:max(calc(100dvh - 4px), 56.1332vw)!important;
            }
        }
        /* A phone held horizontally must keep its iframe within the visible
           viewport so the fixed mobile tab bar remains reachable. */
        @media (max-width:1200px) and (max-height:500px) and (orientation:landscape){
            [data-testid="stMain"] iframe{
                height:calc(100dvh - 4px)!important;
            }
        }
        .stApp{background:#020713!important}
        </style>""", unsafe_allow_html=True
    )
    if "bb10_payload" not in st.session_state:
        st.session_state["bb10_payload"] = {"player": None, "error": ""}
    # Streamlit sessions can survive a login/logout round trip. Never send a
    # previous account's cached paid results to a different authenticated user.
    from usage_analytics_pilot import enabled as pilot_enabled, observe, observe_account, measured, audience_available, set_consent, refresh_consent, end_consent, notice_url, CONSENT_VERSION
    principal = current_principal()
    role = current_role()
    refresh_consent(st.session_state,principal,role)
    if st.session_state.get("bb10_premium_principal") != principal:
        for telemetry_key in ("hz_usage_session","hz_usage_last","hz_account_last","hz_usage_consent","hz_usage_role","hz_account_role","hz_usage_pending"):
            st.session_state.pop(telemetry_key,None)
        # Player Props is paid output too. It must not survive logout or a
        # switch between two accounts that both happen to have Premium.
        st.session_state["bb10_payload"] = {"player": None, "error": ""}
        st.session_state.pop("bb10_props_quota", None)
        st.session_state.pop("bb10_premium_game", None)
        st.session_state.pop("bb10_premium_players", None)
        st.session_state.pop("bb10_premium_scenario", None)
        st.session_state.pop("bb10_premium_minute_scenario", None)
        st.session_state.pop("bb10_premium_backtest", None)
        st.session_state.pop("bb10_premium_flow_saved", None)
        st.session_state.pop("bb10_premium_flow_saves", None)
        st.session_state.pop("bb10_premium_flow_pdf", None)
        st.session_state.pop("bb10_premium_player_averages", None)
        st.session_state.pop("bb10_centre_watch", None)
        st.session_state.pop("bb10_centre_watch_at", None)
        st.session_state.pop("bb10_premium_team_analytics", None)
        st.session_state.pop("bb10_team_analytics_attempt_at", None)
        st.session_state.pop("bb10_team_rating_attempts", None)
        st.session_state.pop("bb10_player_averages_attempt_at", None)
        st.session_state.pop("bb10_admin_report", None)
        st.session_state.pop("bb10_admin_report_at", None)
        st.session_state["bb10_premium_principal"] = principal
        # A session-local counter lets the iframe discard an old search when
        # identity changes, without exposing the OIDC subject to JavaScript.
        st.session_state["bb10_identity_epoch"] = st.session_state.get("bb10_identity_epoch", 0) + 1
    # Existing Streamlit sessions may retain old player payloads without the
    # selected-team minute roster. Invalidate once per data-contract revision
    # so Scenario Lab requests current, entitlement-checked roster data.
    if st.session_state.get("bb10_scenario_evidence_schema") != 5:
        st.session_state.pop("bb10_premium_game", None)
        st.session_state.pop("bb10_premium_scenario", None)
        st.session_state.pop("bb10_premium_players", None)
        st.session_state.pop("bb10_premium_minute_scenario", None)
        st.session_state["bb10_scenario_evidence_schema"] = 5
    # CRITICAL: preload data BEFORE mounting the v1 iframe. Production
    # sometimes discards the initial setComponentValue/home_data message,
    # leaving the dashboard spinning indefinitely. The home snapshot is
    # now supplied in the very first streamlit:render packet.
    if ("bb10_centre_data" not in st.session_state or
            (st.session_state["bb10_centre_data"] or {}).get("free_schema") != SCHEMA):
        st.session_state["bb10_centre_data"] = _safe_centre_live()
        st.session_state["bb10_centre_last_at"] = time.monotonic()
    home_data = st.session_state.get("bb10_centre_data")
    if isinstance(home_data, dict):
        from bestbets_free_analyses import card_leaders
        leader_keys = tuple(row.get("detail_key") for row in card_leaders(home_data))
        lines = st.session_state.get("bb10_free_leader_lines") or {}
        home_data = {
            **home_data,
            "free_leader_lines": lines.get("rows", {}) if lines.get("keys") == leader_keys else {},
            "free_photos_enabled": photo_policy(),
            "calendar_extras": st.session_state.get("bb10_centre_extra_days", {}),
            "calendar_requested_day": st.session_state.get("bb10_centre_requested_day"),
        }
    has_premium = premium_entitled()
    is_admin = role == "admin"
    if pilot_enabled():
        if not st.session_state.get("hz_usage_session"):
            observe(st.session_state,"home")
        observe_account(st.session_state,principal)
    day = warsaw_day()
    quota_info = st.session_state.get("bb10_props_quota") or {}
    if quota_info.get("day") != day.isoformat() or role != "free":
        quota_info = {"day": day.isoformat(), "status": "unknown", "remaining": None}
    props_result = st.session_state["bb10_payload"]
    free_result = role == "free" and props_result.get("free_day") == day.isoformat()
    if not (has_premium or free_result) and props_result.get("player") is not None:
        # Paid analyses never survive a loss of entitlement, even for the same identity.
        props_result = {"player": None, "error": ""}
        st.session_state["bb10_payload"] = props_result
    payload = {
        "brand": _cached_brand(),
        "team_logo_catalog": team_logo_catalog(),
        "usage_enabled": pilot_enabled(),
        "usage_consent_available": audience_available() and not is_admin,
        "usage_consent_granted": pilot_enabled() and not is_admin,
        "usage_consent_status": st.session_state.get("hz_consent_status","off") if not is_admin else "off",
        "usage_notice_url": notice_url() if audience_available() else "",
        "usage_notice_version": CONSENT_VERSION if audience_available() else "",
        "auth": {**auth_context(), "session_epoch": st.session_state.get("bb10_identity_epoch", 0)},
        # Public release has no checkout. Only the isolated billing app handles test sessions.
        "premium_checkout_url": "",
        "props_reply": st.session_state.get("bb10_props_reply"),
        "player": props_result.get("player"),
        "error": props_result.get("error", ""),
        "props_error_code": props_result.get("error_code", ""),
        "props_quota": quota_info if role == "free" else None,
        "home": home_data,
        "player_catalog": st.session_state.get("bb10_player_catalog"),
        "team_recent_results": st.session_state.get("bb10_team_recent_results"),
        "schedule_form": st.session_state.get("bb10_schedule_form"),
        "centre_watch": st.session_state.get("bb10_centre_watch"),
        # No premium averages in guest or free browser payloads.
        "premium_player_averages": (
            st.session_state.get("bb10_premium_player_averages") if has_premium else None
        ),
        # Never disclose paid team trends/ratings to guests or free accounts.
        "premium_team_analytics": (
            st.session_state.get("bb10_premium_team_analytics") if has_premium else None
        ),
        "free_details": st.session_state.get("bb10_free_leader_details"),
        "schedule_game_details": st.session_state.get("bb10_schedule_game_details"),
        # This is intentionally absent for all non-admin identities.
        "admin_report": st.session_state.get("bb10_admin_report") if is_admin else None,
        # Never serialize premium model output into a guest's iframe.
        "premium_simulation": {
            "entitled": has_premium,
            # Snapshot is available only to the verified admin account.
            # No DATABASE_URL, raw forecasts or unpublished model inputs
            # leave Streamlit. The snapshot is cached to avoid frequent reads.
            "tracker_snapshot": _cached_admin_tracker_snapshot(SEASON) if is_admin else None,
            "game": st.session_state.get("bb10_premium_game") if has_premium else None,
            "players": st.session_state.get("bb10_premium_players") if has_premium else None,
            "scenario": st.session_state.get("bb10_premium_scenario") if has_premium else None,
            "minute_scenario": st.session_state.get("bb10_premium_minute_scenario") if has_premium else None,
            "backtest": st.session_state.get("bb10_premium_backtest") if has_premium else None,
            "flow_saved": st.session_state.get("bb10_premium_flow_saved") if has_premium else None,
            "flow_pdf": st.session_state.get("bb10_premium_flow_pdf") if has_premium else None,
        },
    }
    event = COMPONENT(payload=payload, default=None, key="bb10_reference_canvas")
    if not isinstance(event, dict):
        return
    event_id = _plain(event.get("id"))
    if not event_id or event_id == st.session_state.get("bb10_last_event"):
        return
    st.session_state["bb10_last_event"] = event_id
    if event.get("type") == "usage_consent":
        accepted=event.get("accepted")
        if accepted is True and (event.get("notice_version")!=CONSENT_VERSION or
                type(event.get("consent_epoch")) is not int or
                event.get("consent_epoch")!=st.session_state.get("bb10_identity_epoch",0)):
            return
        if not is_admin and set_consent(st.session_state,accepted,principal):
            if accepted is True and pilot_enabled():
                observe(st.session_state,"settings")
                observe_account(st.session_state,principal)
            st.rerun()
        return
    if pilot_enabled():
        observe(st.session_state,event.get("usage_page"),event.get("usage_pages"))
    if event.get("type") == "usage_sample":
        return
    if event.get("type") == "auth_login":
        if auth_configured():
            if not is_admin:
                end_consent(st.session_state,"identity_changed")
            provider = login_provider()
            st.login(provider) if provider else st.login()
        return
    if event.get("type") == "auth_logout":
        if auth_configured() and bool(getattr(st.user, "is_logged_in", False)):
            if not is_admin:
                end_consent(st.session_state,"logout")
            st.logout()
        return
    if event.get("type") == "admin_report":
        # Never infer access from event payload or the browser's visible role.
        if current_role() != "admin":
            return
        now = time.monotonic()
        if now - st.session_state.get("bb10_admin_report_at", 0.0) < 30:
            return
        try:
            from tracker_storage import tracker_backend, read, read_players, read_quarters, tracker_status
            from admin_model_performance import build_model_report, build_quarter_report
            from player_simulation_tracker import player_model_report
            backend = tracker_backend()
            if not backend["remote"]:
                # Missing deployment configuration is not a broken model.
                # Report a structured setup state rather than a huge error
                # banner; no ephemeral SQLite data is passed off as history.
                result = {"season": SEASON, "models": [], "status": "setup_required"}
            else:
                result = build_model_report(read(season=SEASON, config=backend), season=SEASON)
                try:
                    result["tracker_monitor"] = tracker_status(season=SEASON, config=backend)
                except Exception as exc:
                    import logging
                    logging.getLogger(__name__).warning(
                        "Admin tracker monitor temporarily unavailable: %s", type(exc).__name__)
                    result["tracker_monitor"] = {
                        "error": "Nie udało się odczytać monitoringu Trackera."}
                try:
                    result["player_tracking"] = player_model_report(
                        read_players(season=SEASON, config=backend), season=SEASON)
                except (ValueError, TypeError, KeyError, RuntimeError, OSError,
                        ConnectionError, TimeoutError):
                    # The new player archive may be temporarily unavailable;
                    # the existing team-model report remains fully usable.
                    result["player_tracking"] = {
                        "models": [], "error": "Nie udało się odczytać archiwum zawodników."}
                try:
                    result["quarter_tracking"] = build_quarter_report(
                        read_quarters(season=SEASON, config=backend))
                except (ValueError, TypeError, KeyError, RuntimeError, OSError,
                        ConnectionError, TimeoutError):
                    result["quarter_tracking"] = {
                        "models": [], "paired": [], "paired_games": 0,
                        "error": "Nie udało się odczytać archiwum kwart."}
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning(
                "Admin model report temporarily unavailable: %s", type(exc).__name__)
            result = {"season": SEASON, "models": [], "status": "connection_issue"}
        st.session_state["bb10_admin_report"] = result
        st.session_state["bb10_admin_report_at"] = now
        st.rerun()
        return
    if event.get("type") == "premium_player_averages":
        # Authorization comes from Streamlit's verified identity, not JS.
        if not premium_entitled():
            return
        from premium_player_stats import verified_roster_targets
        targets = verified_roster_targets(
            event.get("player_ids"), st.session_state.get("bb10_player_catalog"), limit=8)
        if not targets:
            return
        current = st.session_state.get("bb10_premium_player_averages") or {}
        completed = set(current.get("attempted_ids") or [])
        pending = [target for target in targets if target["id"] not in completed]
        if not pending:
            return
        # Eight at most per page, three concurrent ESPN calls. The normalized
        # gamelog cache avoids re-downloading a player's entire season.
        from concurrent.futures import ThreadPoolExecutor, as_completed
        rows = dict(current.get("rows") or {})
        id_rows = dict(current.get("id_rows") or {})
        unavailable = set(current.get("unavailable_ids") or [])
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {
                executor.submit(_cached_premium_player_history,
                                target["id"], target["name"], target["team"]): target
                for target in pending
            }
            for future in as_completed(futures):
                target = futures[future]
                try:
                    stats = future.result()
                    player_stats = (stats.get("id_rows") or {}).get(target["id"])
                    if player_stats:
                        id_rows[target["id"]] = {
                            **player_stats, "sample_source": stats.get("source", "ESPN"),
                            "partial": bool(stats.get("partial", True)),
                        }
                        rows.update(stats.get("rows") or {})
                        unavailable.discard(target["id"])
                    else:
                        unavailable.add(target["id"])
                except Exception as exc:
                    import logging
                    logging.getLogger(__name__).warning(
                        "ESPN athlete history unavailable (%s): %s",
                        target["id"], type(exc).__name__)
                    unavailable.add(target["id"])
                completed.add(target["id"])
        st.session_state["bb10_premium_player_averages"] = {
            "rows": rows, "id_rows": id_rows, "attempted_ids": sorted(completed),
            "unavailable_ids": sorted(unavailable),
            "season": "2026/27", "source": "ESPN · sezonowe historie zawodników",
            "scope": "zweryfikowane występy · kolumna MECZE (GP)",
            "partial": True,
        }
        st.rerun()
        return
    if event.get("type") == "premium_team_analytics":
        # The user-controlled browser cannot authorize or supply metrics.
        if not premium_entitled():
            return
        now = time.monotonic()
        if now - st.session_state.get("bb10_team_analytics_attempt_at", 0.0) < 60:
            return
        st.session_state["bb10_team_analytics_attempt_at"] = now
        try:
            result = _cached_premium_team_analytics()
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning(
                "Premium team analytics temporarily unavailable: %s", type(exc).__name__)
            result = {"teams": {}, "source": "ESPN / NBA Stats", "partial": True,
                      "error": "Zaawansowane statystyki drużyn są chwilowo niedostępne."}
        st.session_state["bb10_premium_team_analytics"] = result
        st.rerun()
        return
    if event.get("type") == "premium_team_detail":
        # Individual boxscore-based ratings only after server-side entitlement.
        if not premium_entitled():
            return
        team_code = _plain(event.get("team")).upper()
        if team_code not in TEAM_FULL:
            return
        timestamps = st.session_state.setdefault("bb10_team_rating_attempts", {})
        now = time.monotonic()
        if now - timestamps.get(team_code, 0.0) < 20:
            return
        timestamps[team_code] = now
        current = st.session_state.get("bb10_premium_team_analytics")
        if not isinstance(current, dict):
            current = _cached_premium_team_analytics()
        existing = (current.get("teams") or {}).get(team_code) or {}
        if existing.get("rating_attempted") or all(
                isinstance(existing.get(key), (int, float)) for key in ("off", "def", "pace")):
            return
        rating = None
        try:
            rating = _cached_premium_team_boxscore_rating(team_code)
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning(
                "Team boxscore ratings unavailable (%s): %s", team_code, type(exc).__name__)
        teams = dict(current.get("teams") or {})
        teams[team_code] = {**existing, **(rating or {}), "rating_attempted": True}
        st.session_state["bb10_premium_team_analytics"] = {**current, "teams": teams}
        st.rerun()
        return
    if event.get("type") == "premium_sim_backtest":
        # Triggered only by a paid user's click. The season, window, models
        # and source history are chosen by the server, never by event payload.
        if not premium_entitled():
            return
        st.session_state["bb10_premium_backtest"] = measured("backtest", backtest_for_entitled_user)
        st.rerun()
        return
    if event.get("type") in ("premium_sim_flow_save", "premium_sim_flow_export"):
        # The browser supplies ONLY fixture identity and chosen server-backed
        # variant. Never serialize a browser-supplied point value or PDF.
        if not premium_entitled():
            return
        import re
        day = _plain(event.get("date"))
        game_id = _plain(event.get("game_id"))
        model_id = _plain(event.get("model_id"))
        variant = _plain(event.get("variant"))
        if (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)
                or not re.fullmatch(r"\d{1,30}", game_id)
                or model_id not in ("legacy_v72", "research_form_v74", "research_context_v75")
                or variant not in ("base", "scenario")):
            return
        base = st.session_state.get("bb10_premium_game") or {}
        if (base.get("date") != day or str(base.get("game_id")) != game_id
                or base.get("model_id") != model_id or base.get("error")):
            return
        # Only finalized 5,000-run output is eligible for a Flow download.
        if variant == "base":
            flow = base.get("flow")
            stats = base
        else:
            prior = st.session_state.get("bb10_premium_scenario") or {}
            if (prior.get("date") != day or str(prior.get("game_id")) != game_id
                    or prior.get("model_id") != model_id or prior.get("error")):
                return
            flow = prior.get("scenario_flow")
            stats = prior.get("scenario") or {}
        if (not isinstance(flow, dict) or flow.get("available") is not True
                or flow.get("n_sims") != 5000
                or any(not isinstance(stats.get(k), (int, float))
                       for k in ("away_points", "home_points"))):
            return
        saved = {
            "date": day, "game_id": game_id, "model_id": model_id,
            "variant": variant, "away": _plain(base.get("away")),
            "home": _plain(base.get("home")), "flow": flow,
            "summary": {k: float(stats[k]) for k in ("away_points", "home_points")},
        }
        if event["type"] == "premium_sim_flow_save":
            # Session-only save, not a database or a false cross-device sync.
            history = st.session_state.setdefault("bb10_premium_flow_saves", [])
            history[:] = [row for row in history if not (
                row["date"] == day and row["game_id"] == game_id
                and row["model_id"] == model_id and row["variant"] == variant)]
            history.append(saved)
            del history[:-8]
            st.session_state["bb10_premium_flow_saved"] = {
                k: saved[k] for k in ("date", "game_id", "model_id", "variant")}
        else:
            try:
                from flow_report import build_flow_pdf
                pdf = build_flow_pdf(
                    day=day, game_id=game_id, model_id=model_id,
                    away=saved["away"], home=saved["home"],
                    stats=saved["summary"], flow=flow, variant=variant)
                if len(pdf) > 200_000:
                    raise ValueError("Report PDF over size limit")
                st.session_state["bb10_premium_flow_pdf"] = {
                    "date": day, "game_id": game_id,
                    "model_id": model_id, "variant": variant,
                    "content_base64": b64encode(pdf).decode("ascii")}
            except (ImportError, ValueError, TypeError, RuntimeError) as exc:
                import logging
                logging.getLogger(__name__).warning(
                    "Premium Flow PDF export unavailable: %s", type(exc).__name__)
                st.session_state["bb10_premium_flow_pdf"] = None
        st.rerun()
        return
    if event.get("type") == "premium_sim_player_minutes":
        # This is a player-level sensitivity only, not a team Monte Carlo.
        # Client inputs are NEVER trusted without repeating Premium and
        # verified future-game / per-model ESPN-history checks on the server.
        if not premium_entitled():
            return
        import re
        day = _plain(event.get("date"))
        game_id = _plain(event.get("game_id"))
        model_id = _plain(event.get("model_id"))
        name = _plain(event.get("player_name"))
        team = _plain(event.get("team"))
        delta = event.get("minute_delta")
        if (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)
                or not re.fullmatch(r"\d{1,30}", game_id)
                or model_id not in ("legacy_v72", "research_form_v74", "research_context_v75")
                or not name or len(name) > 70
                or not re.fullmatch(r"[A-Z]{3}", team)
                or type(delta) is not int or not -5 <= delta <= 5):
            return
        result = measured("minutes", player_minutes_scenario_for_entitled_user,
            day, game_id, model_id, name, team, delta)
        st.session_state["bb10_premium_minute_scenario"] = {
            "date": day, "game_id": game_id, "model_id": model_id,
            "name": name, "team": team, "minute_delta": delta, **result}
        st.rerun()
        return
    if event.get("type") == "premium_sim_scenario":
        if not premium_entitled():
            return
        import re
        day = _plain(event.get("date"))
        game_id = _plain(event.get("game_id"))
        model_id = _plain(event.get("model_id"))
        pct = event.get("pace_pct")
        away_pct = event.get("off_away_pct", 0)
        home_pct = event.get("off_home_pct", 0)
        if (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)
                or not re.fullmatch(r"\d{1,30}", game_id)
                or model_id not in ("legacy_v72", "research_form_v74", "research_context_v75")
                or any(type(v) is not int or not -5 <= v <= 5
                       for v in (pct, away_pct, home_pct))):
            return
        result = measured("scenario", scenario_for_entitled_user,
            day, game_id, model_id, pct,
            off_away_pct=away_pct, off_home_pct=home_pct)
        st.session_state["bb10_premium_scenario"] = {
            "date": day, "game_id": game_id, "model_id": model_id,
            "pace_pct": pct, "off_away_pct": away_pct,
            "off_home_pct": home_pct, **result}
        st.rerun()
        return
    if event.get("type") in ("premium_sim_game", "premium_sim_players"):
        # Entitlement is read from the *server*, never the browser event.
        if not premium_entitled():
            return
        import re
        day = _plain(event.get("date"))
        game_id = _plain(event.get("game_id"))
        model_id = _plain(event.get("model_id"))
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            return
        if not re.fullmatch(r"\d{1,30}", game_id):
            return
        if model_id not in ("legacy_v72", "research_form_v74", "research_context_v75"):
            return
        try:
            today = pd.Timestamp.now(tz="Europe/Warsaw").tz_localize(None).normalize()
            if abs((pd.Timestamp(day)-today).days) > 366:
                return
        except (ValueError, TypeError, OverflowError):
            return
        is_players = event["type"] == "premium_sim_players"
        # Explicit manual refresh is limited to a real future fixture and
        # throttled to once every 180 seconds per session. The ESPN source
        # refresh is never triggered by an unauthenticated/free visitor.
        if is_players and event.get("refresh") is True:
            since = st.session_state.get("bb10_espn_refresh_at", 0.0)
            now_refresh = time.monotonic()
            if not since or now_refresh - float(since) >= 180:
                from bestbets_simulations_canvas import (
                    _day_for_simulations, _selected_injury_watch, _game_players,
                    _fresh_selected_injury_feed)
                selected = next((fixture for fixture in
                    _day_for_simulations(day).get("games", [])
                    if str(fixture.get("id")) == game_id), None)
                start = pd.to_datetime((selected or {}).get("start"),
                                       utc=True, errors="coerce")
                if (selected and selected.get("state") == "scheduled"
                        and pd.notna(start)
                        and start > pd.Timestamp.now(tz="UTC")):
                    st.session_state["bb10_espn_refresh_at"] = now_refresh
                    try:
                        _fresh_selected_injury_feed.clear()
                        _fresh_selected_injury_feed()
                    except Exception as exc:
                        import logging
                        logging.getLogger(__name__).warning(
                            "ESPN manual refresh failed: %s", type(exc).__name__)
                    from bestbets_simulations_canvas import (
                        _fresh_selected_team_injuries,
                        _official_selected_injury_feed)
                    _fresh_selected_team_injuries.clear()
                    _official_selected_injury_feed.clear()
                    _selected_injury_watch.clear(day, game_id)
                    from bestbets_simulations_canvas import _v75_player_evidence, _game_simulation
                    for variant in ("legacy_v72", "research_form_v74", "research_context_v75"):
                        _game_players.clear(day, game_id, variant)
                    _v75_player_evidence.clear(day, game_id)
                    _game_simulation.clear(day, game_id, "research_context_v75")
                    st.session_state.pop("bb10_premium_minute_scenario", None)
                    if model_id == "research_context_v75":
                        st.session_state.pop("bb10_premium_scenario", None)
                        updated = simulation_for_entitled_user(day, game_id, model_id=model_id)
                        st.session_state["bb10_premium_game"] = {
                            "date": day, "game_id": game_id, **updated, "model_id": model_id}
                    # Team rosters may change during the season. Re-check the
                    # cache after a verified manual ESPN refresh.
                    from bestbets_simulations_canvas import _minute_roster_for_fixture
                    _minute_roster_for_fixture.clear(
                        str(selected["away"]), str(selected["home"]))
        result = measured("player_simulation" if event.get("type")=="premium_sim_players" else "simulation", simulation_for_entitled_user,
            day, game_id, players=is_players, model_id=model_id)
        key = "bb10_premium_players" if is_players else "bb10_premium_game"
        st.session_state[key] = {"date": day, "game_id": game_id,
                                 **result, "model_id": model_id}
        if not is_players:
            st.session_state.pop("bb10_premium_players", None)
            st.session_state.pop("bb10_premium_minute_scenario", None)
        st.rerun()
        return
    if event.get("type") == "free_leader_details":
        # Only one verified leaderboard row from the trusted server snapshot
        # can trigger a boxscore read. Client-supplied athlete IDs are ignored.
        key = event.get("key")
        snapshot = st.session_state.get("bb10_centre_data") or {}
        leader = select_leader(snapshot, key)
        if leader is None:
            st.session_state["bb10_free_leader_details"] = {
                "key": key if isinstance(key, str) and len(key) == 64 else "",
                "data": None, "error": "Lista liderów została zaktualizowana. Otwórz szczegóły ponownie.",
            }
            st.rerun()
            return
        try:
            details = _cached_free_details(leader)
            st.session_state["bb10_free_leader_details"] = {
                "key": key, "data": details, "error": "",
            }
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning("Free boxscore unavailable: %s", type(exc).__name__)
            st.session_state["bb10_free_leader_details"] = {
                "key": key, "data": None,
                "error": "Pełne statystyki tego meczu są chwilowo niedostępne w ESPN.",
            }
        st.rerun()
        return
    if event.get("type") == "player_catalog":
        # Do not delay first-paint Centrum: fetch full 30-team player index
        # only after explicit interaction with the picker.
        last = st.session_state.get("bb10_player_catalog_at", 0.0)
        force = event.get("force") is True
        last_force = st.session_state.get("bb10_player_catalog_force_at", 0.0)
        allowed_force = force and (not last_force or time.monotonic()-last_force >= 180)
        if (allowed_force or "bb10_player_catalog" not in st.session_state
                or time.monotonic()-last >= 3600):
            try:
                st.session_state["bb10_player_catalog"] = (
                    _refresh_centre_player_catalog() if allowed_force else _cached_centre_player_catalog())
            except Exception:
                st.session_state["bb10_player_catalog"] = {
                    "players": [],
                    "coverage": {"missing_teams": list(TEAM_FULL)},
                    "error": "Nie udało się pobrać pełnej listy ESPN. Spróbuj ponownie.",
                }
            st.session_state["bb10_player_catalog_at"] = time.monotonic()
            if allowed_force:
                st.session_state["bb10_player_catalog_force_at"] = time.monotonic()
                st.session_state.pop("bb10_premium_player_averages", None)
        st.rerun()
        return
    if event.get("type") == "schedule_game_details":
        # Only allow ESPN summaries for a game already present in this session's
        # trusted NBA scoreboard. Do not accept arbitrary IDs or team names.
        import re
        game_id = _plain(event.get("game_id"))
        day = _plain(event.get("date"))
        if not re.fullmatch(r"\d{6,15}", game_id) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            return
        snapshot = st.session_state.get("bb10_centre_data") or {}
        original = snapshot.get("calendar_games") or []
        extra = (st.session_state.get("bb10_centre_extra_days") or {}).get(day) or {}
        trusted = list(original) + list(extra.get("games") or [])
        game = next((g for g in trusted
                     if isinstance(g, dict) and str(g.get("id")) == game_id
                     and g.get("day") == day and g.get("state") in ("scheduled", "live", "final")), None)
        if game is None:
            st.session_state["bb10_schedule_game_details"] = {
                "id": game_id, "day": day, "data": None,
                "error": "Ten mecz nie jest dostępny w potwierdzonym terminarzu ESPN."
            }
            st.rerun()
            return
        away, home = game.get("away"), game.get("home")
        try:
            if away not in TEAM_FULL or home not in TEAM_FULL or away == home:
                raise ValueError("Nieprawidłowe drużyny")
            if game["state"] == "scheduled":
                details = _cached_schedule_history_pregame(game_id, away, home, str(game.get("start") or ""))
            else:
                fetch = (_cached_schedule_details_live if game["state"] == "live"
                         else _cached_schedule_details_final)
                details = fetch(game_id, away, home)
            st.session_state["bb10_schedule_game_details"] = {
                "id": game_id, "day": day, "data": details, "error": ""
            }
        except Exception as exc:
            import logging
            logging.getLogger(__name__).warning(
                "Schedule boxscore unavailable: %s", type(exc).__name__)
            st.session_state["bb10_schedule_game_details"] = {
                "id": game_id, "day": day, "data": None,
                "error": ("Historia ESPN jest chwilowo niedostępna." if game["state"] == "scheduled"
                          else "Szczegółowe statystyki ESPN są chwilowo niedostępne.")
            }
        st.rerun()
        return
    if event.get("type") == "home_date":
        # Only a valid calendar date can trigger the server-side NBA query.
        # Keep the request isolated from Props, initial page and resizing.
        import re
        raw_date=_plain(event.get("date"))
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
            return
        try:
            chosen=pd.Timestamp(raw_date)
            today=pd.Timestamp.now(tz="Europe/Warsaw").tz_localize(None).normalize()
            if abs((chosen-today).days)>366:
                return
        except (ValueError,TypeError,OverflowError):
            return
        try:
            response=_cached_centre_day(raw_date)
        except Exception:
            response={"date":raw_date,"games":[],"error":"Nie udało się pobrać terminarza z ESPN.","complete":False}
        if (event.get("schedule_form") is True and chosen < today
                and "2026-10-01" <= raw_date <= "2027-09-30"):
            try:
                packet = _schedule_form_on(raw_date)
            except (ValueError, RuntimeError, OSError):
                packet = None
            st.session_state["bb10_schedule_form"] = {"day": raw_date, "packet": packet}
        extras=st.session_state.setdefault("bb10_centre_extra_days",{})
        extras[raw_date]=response
        if len(extras)>24:
            del extras[next(iter(extras))]
        st.session_state["bb10_centre_requested_day"]=raw_date
        st.rerun()
        return
    if event.get("type") == "home_data":
        # Lazy after first paint. Refresh every 2 minutes while home is
        # visible. The shared cache avoids repeated requests per visitor.
        now=time.monotonic()
        last=st.session_state.get("bb10_centre_last_at",0.0)
        force=event.get("force") is True
        # Honor manual refresh with per-session rate limiting. The shared
        # TTL remains the authority to avoid abusing public NBA endpoints.
        if "bb10_centre_data" not in st.session_state or now-last>=120.0 or (force and now-last>=25.0):
            st.session_state["bb10_centre_data"] = _safe_centre_live()
            st.session_state["bb10_centre_last_at"] = now
        if event.get("include_leader_lines") is True:
            from bestbets_free_analyses import card_leaders
            leaders = tuple(card_leaders(st.session_state.get("bb10_centre_data") or {}))
            keys = tuple(row.get("detail_key") for row in leaders)
            prior_lines = st.session_state.get("bb10_free_leader_lines") or {}
            if keys and (keys != prior_lines.get("keys") or now - prior_lines.get("attempted_at", -120.0) >= 120.0):
                st.session_state["bb10_free_leader_lines"] = {
                    "keys": keys, "attempted_at": now, "rows": _cached_free_leader_lines(leaders),
                }
        if event.get("include_team_form") is True and now-st.session_state.get("bb10_team_recent_attempt_at",-120.0)>=120.0:
            st.session_state["bb10_team_recent_attempt_at"]=now
            try:
                st.session_state["bb10_team_recent_results"]=_cached_team_recent_results()
            except Exception:
                st.session_state["bb10_team_recent_results"]={"season_year":2027,"coverage":"unavailable","stale":False,"teams":{}}
        if isinstance(event.get("watch_ids"), list) and now-st.session_state.get("bb10_centre_watch_at",-30.0)>=15.0:
            from bestbets_centre_watch import watch_targets, latest_verified_appearance
            from concurrent.futures import ThreadPoolExecutor, as_completed
            targets=watch_targets(event["watch_ids"], st.session_state.get("bb10_player_catalog"),
                                  (st.session_state.get("bb10_centre_data") or {}).get("players", []))
            requested=[str(value) for value in event["watch_ids"][:3]
                       if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value)<=12]
            rows={}
            form=st.session_state.get("bb10_team_recent_results") or {}
            st.session_state["bb10_centre_watch_at"]=now
            with ThreadPoolExecutor(max_workers=3) as executor:
                futures={executor.submit(_cached_centre_watch_history,target["id"],target["name"],target["team"]):target
                         for target in targets}
                for future in as_completed(futures):
                    target=futures[future]
                    try:
                        logs,meta=future.result()
                        row=latest_verified_appearance(logs,meta,target["id"],form)
                        if row is not None:
                            rows[target["id"]]=row
                    except Exception:
                        # Unavailable is not zero; do not expose source exceptions.
                        pass
            st.session_state["bb10_centre_watch"]={"ids": sorted(set(requested)), "rows":rows,
                                                  "source":"ESPN",
                                                  "as_of_utc":pd.Timestamp.now(tz="UTC").isoformat()}
        elif isinstance(event.get("watch_ids"), list):
            prior=st.session_state.get("bb10_centre_watch") or {}
            remaining=max(0.0,15.0-(now-st.session_state.get("bb10_centre_watch_at",now)))
            st.session_state["bb10_centre_watch"]={**prior,"retry_after_utc":
                (pd.Timestamp.now(tz="UTC")+pd.Timedelta(seconds=remaining+1)).isoformat()}
        st.rerun()
        return
    action = event.get("type")
    if action == "props_matchup" and props_result.get("player"):
        last = st.session_state.get("bb10_matchup_at", 0)
        if time.monotonic() - last >= 60:
            st.session_state["bb10_matchup_at"] = time.monotonic()
            player = props_result["player"]
            player.update(props_context(player["team"], SEASON))
            st.rerun()
        return
    if action not in ("search", "props_quota"):
        return
    quota = configured_quota() if role == "free" else None

    def save_quota(remaining):
        st.session_state["bb10_props_quota"] = {
            "day": day.isoformat(), "remaining": remaining,
            "status": "ready" if remaining is not None else "unavailable",
        }

    if action == "props_quota":
        if role == "free":
            try:
                save_quota(quota.remaining(principal, day) if quota else None)
            except QuotaUnavailable:
                save_quota(None)
            st.rerun()
        return

    st.session_state["bb10_props_reply"] = event_id
    if not has_premium and role != "free":
        st.session_state["bb10_payload"] = {
            "player": None, "error_code": "login",
            "error": "Zaloguj się, aby użyć dziennej analizy Free lub dostępu Premium.",
        }
        st.rerun()
        return

    query = _plain(event.get("query"))
    athlete_id = _plain(event.get("player_id"))
    # Keep a successfully authorized result visible if a later request fails.
    error = ""
    error_code = ""
    try:
        if not 0 < len(query) <= 280:
            raise ValueError("Wpisz zapytanie o długości do 280 znaków.")

        def analyze():
            return measured("props", _research, query, athlete_id)

        if has_premium:
            st.session_state["bb10_payload"] = {"player": analyze(), "error": ""}
        else:
            if quota is None:
                raise QuotaUnavailable
            player = quota.run(principal, day, analyze)
            save_quota(0)
            st.session_state["bb10_payload"] = {"player": player, "free_day": day.isoformat(), "error": ""}
    except QuotaUsed:
        save_quota(0)
        error_code = "quota_used"
        error = "Wykorzystano dzienną analizę Free. Limit odnowi się o północy czasu warszawskiego."
    except QuotaUnavailable:
        save_quota(None)
        error_code = "quota_unavailable"
        error = "Chwilowo nie można potwierdzić dostępności analizy Free. Spróbuj ponownie."
    except (ValueError, KeyError, RuntimeError, TypeError, IndexError, OSError) as exc:
        error = str(exc)[:280] or "Analiza nie jest teraz dostępna."
    if error:
        st.session_state["bb10_payload"] = {**props_result, "error": error, "error_code": error_code}
    st.rerun()

