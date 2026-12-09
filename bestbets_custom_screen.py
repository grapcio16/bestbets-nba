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

import account_display_preferences
import account_registry
from teams import TEAM_FULL
from bestbets_free_analyses import SCHEMA, photo_policy, select_leader
from bestbets_simulations_canvas import (premium_entitled, simulation_for_entitled_user,
                                         scenario_for_entitled_user,
                                         player_minutes_scenario_for_entitled_user,
                                         backtest_for_entitled_user,
                                         simulation_models_for_role)
from access_control import (auth_configured, auth_context, current_principal,
                            current_role, login_provider)
from premium_offer_contract import offer_preview
from streamlit.components.v1 import declare_component

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "bestbets_reference_frontend"
COMPONENT = declare_component("bestbets_reference_canvas_v10", path=str(FRONTEND))
SEASON = "2026-27"


def premium_checkout_url() -> str:
    """Fail closed on legacy public Payment Links during #240 migration.

    The dedicated tester-only billing sandbox is unaffected. No public
    checkout is available until the new server-owned plan and fulfillment
    contract passes the separate launch gates.
    """
    return ""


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

@st.cache_data(ttl=3600, max_entries=2, show_spinner=False)
def _cached_centre_player_catalog(force_refresh: bool = False):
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


@st.cache_data(ttl=3*3600, max_entries=512, show_spinner=False)
def _cached_premium_player_history(player_id: str, name: str, team: str) -> dict:
    """Fetch a verified athlete's season, with a bounded real-boxscore fallback.

    Only called for server-verified roster athletes after Premium entitlement
    is confirmed. ESPN's season gamelog includes each completed appearance;
    request-size and concurrency are bounded by the caller.
    """
    from premium_player_stats import load_verified_player_history

    return load_verified_player_history(player_id, name, team, SEASON)


@st.cache_data(ttl=300, max_entries=512, show_spinner=False)
def _cached_centre_watch_history(player_id: str, name: str, team: str):
    from espn_player_data import detailed_espn_gamelog
    return detailed_espn_gamelog(player_id, name, team, SEASON)


@st.cache_data(ttl=120, max_entries=2, show_spinner=False)
def _cached_team_recent_results() -> dict:
    from bestbets_team_recent import load_team_recent_results
    return load_team_recent_results()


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



def _research(query: str) -> dict:
    """Run the existing strict athlete resolver and verified season analysis."""
    from core import norm_name, normalize_logs
    from mvp_app import _zone, get_logs
    from mvp_prop_ui import _match_proposals, _run_research
    from prop_search import parse_prop_batch
    from props_matchup import player_h2h
    from screenshot_ui import _safe_catalog
    from season_props import PROPS_MARKETS, clean_player_season
    from sources import schedule
    from team_logos import logo_data_uri
    from teams import TEAM_FULL

    parsed, errors = parse_prop_batch(query.strip(), max_items=1)
    if errors:
        raise ValueError("; ".join(str(error) for error in errors)[:240])
    if len(parsed) != 1:
        raise ValueError("Wpisz jedno zdarzenie: imię i nazwisko, OVER/UNDER, linia oraz rynek.")
    catalog, coverage = _safe_catalog(0)
    if catalog is None or catalog.empty:
        raise ValueError("Nie udało się pobrać aktualnego katalogu zawodników NBA.")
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

    def get_props_schedule(nonce):
        return schedule(refresh=nonce > 0, preserve_conflicts=True)

    zone = _zone()
    # Existing V12 preferences govern presentation; never change UTC quota.
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    preferred_zone = (st.session_state.get("bb10_display_preferences") or {}).get("timeZone")
    if isinstance(preferred_zone, str) and preferred_zone:
        try:
            zone = ZoneInfo(preferred_zone)
        except (ValueError, ZoneInfoNotFoundError):
            pass
    today = pd.Timestamp.now(tz=zone).date()
    show_matchup_context = premium_entitled()
    table, histories, fixtures, notices = _run_research(
        proposals, SEASON, 0, today, zone,
        get_props_schedule, get_normalized_logs, nearest_props=True,
        include_matchup_context=show_matchup_context,
    )
    if table is None or table.empty:
        raise ValueError("Źródło NBA nie zwróciło potwierdzonej analizy.")
    row = table.iloc[0]
    if pd.isna(row.get("Występy sezon")):
        raise ValueError(
            "Brak pełnej zweryfikowanej historii sezonu dla tego zawodnika."
        )
    name = _plain(row.get("Zawodnik"))
    team = _plain(row.get("Drużyna"))
    player_id = _plain(row.get("_espn_id"))
    raw = histories.get(norm_name(name))
    event = fixtures.get(team)
    event = event if isinstance(event, dict) and not event.get("ambiguous") else {}
    asof = event.get("asof_utc") or pd.Timestamp.now(tz="UTC")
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
    if market not in PROPS_MARKETS:
        raise ValueError("Nieobsługiwany rynek zawodnika.")
    line = _number(row.get("Linia"))
    if line is None or line < 0 or line > 150:
        raise ValueError("Niepoprawna linia w analizowanym zdarzeniu.")
    side = _plain(row.get("Wybór")).upper()
    if side not in ("OVER", "UNDER"):
        side = "OVER"
    opponent = _plain(event.get("opponent"))
    # No player portraits from ESPN/NBA are licensed for HOOPZARO yet.
    # Keep this empty even for valid athlete IDs; the frontend uses its
    # original identity artwork and the separately loaded team logo.
    photo = ""
    logo = ""
    try:
        if team in TEAM_FULL:
            logo = logo_data_uri(team) or ""
    except (RuntimeError, ValueError, KeyError, TypeError):
        pass

    start_label = ""
    next_fixture = None
    if (event.get("start_utc") is not None and opponent in TEAM_FULL
            and event.get("provider") in ("ESPN", "NBA CDN")
            and str(event.get("game_id") or "").isdigit()
            and event.get("venue") in ("home", "away")):
        time = pd.to_datetime(event["start_utc"], errors="coerce", utc=True)
        if not pd.isna(time):
            start_label = time.tz_convert(zone).strftime("%d.%m %H:%M")
            next_fixture = {
                "game_id": event["game_id"], "provider": event["provider"],
                "simulation_game_id": event["game_id"] if event["provider"] == "ESPN" else None,
                "start_utc": time.isoformat(), "opponent": opponent, "venue": event["venue"],
            }
    if next_fixture is None:
        opponent = ""
    context = (event.get("defense_context") or {}) if show_matchup_context and next_fixture else {}
    points = (context.get("markets") or {}).get("PTS") or {}
    defense = _number(points.get("season"))
    defense_recent = _number(points.get("last10"))
    if next_fixture and show_matchup_context:
        context = {**context, "h2h": player_h2h(raw, player_id, opponent, SEASON, asof)}
    return {
        "name": name,
        "team": team,
        "position": _plain(row.get("Pozycja")),
        "opponent": opponent,
        "opponent_full": TEAM_FULL.get(opponent, opponent),
        "next_game": start_label,
        "next_fixture": next_fixture,
        "photo": photo,
        "logo": logo,
        "season": SEASON,
        "market": market,
        "line": line,
        "side": side,
        "games": records,
        "defense": defense,
        "defense_recent": defense_recent,
        "matchup_context": context,
        "source": _plain(row.get("Źródło statystyk")) or "NBA / ESPN",
        "notices": [str(x)[:150] for x in notices[:3]] if notices else [],
    }


def main() -> None:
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
        @media (max-width:768px), (max-width:1200px) and (max-height:500px) and (orientation:landscape){
            [data-testid="stAppViewContainer"],[data-testid="stMain"]{
                min-height:100dvh!important
            }
            [data-testid="stMain"] iframe{
                /* Keep the Cloud viewer controls below, not over our nav.
                   Reserve a host-owned shelf; never hide provider controls. */
                height:calc(100vh - 60px)!important;
                height:calc(100dvh - 60px - env(safe-area-inset-bottom, 0px))!important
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
    refresh_consent(st.session_state,principal,current_role())
    principal_changed = st.session_state.get("bb10_premium_principal") != principal
    if principal_changed:
        for telemetry_key in ("hz_usage_session","hz_usage_last","hz_account_last","hz_usage_consent","hz_usage_role","hz_account_role","hz_usage_pending"):
            st.session_state.pop(telemetry_key,None)
        # Player Props is paid output too. It must not survive logout or a
        # switch between two accounts that both happen to have Premium.
        st.session_state["bb10_payload"] = {"player": None, "error": ""}
        st.session_state.pop("bb10_premium_game", None)
        st.session_state.pop("bb10_premium_players", None)
        st.session_state.pop("bb10_premium_scenario", None)
        st.session_state.pop("bb10_premium_minute_scenario", None)
        st.session_state.pop("bb10_premium_backtest", None)
        st.session_state.pop("bb10_admin_backtest", None)
        st.session_state.pop("bb10_admin_backtest_event", None)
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
        st.session_state.pop("bb10_display_preferences", None)
        st.session_state.pop("bb10_display_preferences_storage", None)
        st.session_state.pop("bb10_display_preferences_event", None)
        st.session_state.pop("bb10_free_props_day", None)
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
        home_data = {
            **home_data,
            "free_photos_enabled": photo_policy(),
            "calendar_extras": st.session_state.get("bb10_centre_extra_days", {}),
            "calendar_requested_day": st.session_state.get("bb10_centre_requested_day"),
        }
    has_premium = premium_entitled()
    role = current_role()
    is_admin = role == "admin"
    previous_role = st.session_state.get("bb10_props_role")
    if (not principal_changed and previous_role is not None
            and previous_role != role and "admin" in (previous_role, role)):
        # Invalidate outstanding admin events on same-account privilege changes.
        st.session_state["bb10_identity_epoch"] = st.session_state.get("bb10_identity_epoch", 0) + 1
    simulation_model_ids = simulation_models_for_role(role)
    simulation_result_keys = {
        "game": "bb10_premium_game",
        "players": "bb10_premium_players",
        "scenario": "bb10_premium_scenario",
        "minute_scenario": "bb10_premium_minute_scenario",
        "flow_saved": "bb10_premium_flow_saved",
        "flow_pdf": "bb10_premium_flow_pdf",
    }
    simulation_results = {}
    for field, key in simulation_result_keys.items():
        result = st.session_state.get(key)
        if (not has_premium or not isinstance(result, dict)
                or result.get("model_id") not in simulation_model_ids
                or (field in ("flow_saved", "flow_pdf") and not is_admin)):
            st.session_state.pop(key, None)
            simulation_results[field] = None
        elif is_admin:
            simulation_results[field] = result
        else:
            # Keep public score distributions while projecting out the
            # research-only quarter and Flow data at the component boundary.
            simulation_results[field] = {
                name: value for name, value in result.items()
                if name not in ("flow", "baseline_flow", "scenario_flow")
            }
    # Retire the old simulation payload even in an existing admin session.
    st.session_state.pop("bb10_premium_backtest", None)
    if not is_admin:
        for key in ("bb10_admin_report", "bb10_admin_report_at", "bb10_admin_backtest", "bb10_admin_backtest_event"):
            st.session_state.pop(key, None)
        st.session_state.pop("bb10_premium_flow_saves", None)
    free_enabled = role == "free" and account_registry.free_props_enabled()
    if pilot_enabled():
        if not st.session_state.get("hz_usage_session"):
            observe(st.session_state,"home")
        observe_account(st.session_state,principal)
    if role != st.session_state.get("bb10_props_role"):
        st.session_state["bb10_payload"] = {"player": None, "error": ""}
        st.session_state.pop("bb10_free_props_day", None)
        st.session_state["bb10_props_role"] = role
    free_result = account_registry.can_show_free_result(
        role, free_enabled, st.session_state.get("bb10_free_props_day"), account_registry.utc_quota_day(),
    )
    if not (has_premium or free_result):
        st.session_state["bb10_payload"]["player"] = None
        st.session_state.pop("bb10_free_props_day", None)
    has_account = bool(principal and principal != "guest" and role in ("free", "premium", "admin"))
    durable_preferences = has_account and account_display_preferences.enabled()
    if durable_preferences and "bb10_display_preferences_storage" not in st.session_state:
        available, stored = account_display_preferences.load()
        if stored is not None:
            st.session_state["bb10_display_preferences"] = stored
        # A session-only selection made before this store was enabled is
        # still usable but needs explicit confirmation to be saved.
        st.session_state["bb10_display_preferences_storage"] = (
            "storageUnavailable" if not available else
            "sessionStorage" if stored is None and "bb10_display_preferences" in st.session_state else
            "accountStorage"
        )
    payload = {
        "brand": _cached_brand(),
        "usage_enabled": pilot_enabled(),
        "usage_consent_available": audience_available() and not is_admin,
        "usage_consent_granted": pilot_enabled() and not is_admin,
        "usage_consent_status": st.session_state.get("hz_consent_status","off") if not is_admin else "off",
        "usage_notice_url": notice_url() if audience_available() else "",
        "usage_notice_version": CONSENT_VERSION if audience_available() else "",
        "auth": {**auth_context(), "session_epoch": st.session_state.get("bb10_identity_epoch", 0)},
        "display_preferences": st.session_state.get("bb10_display_preferences") if has_account else None,
        "display_preferences_storage": st.session_state.get("bb10_display_preferences_storage")
        if durable_preferences else None,
        "display_preferences_event": st.session_state.get("bb10_display_preferences_event") if has_account else None,
        "premium_checkout_url": premium_checkout_url(),
        "premium_offer": offer_preview(),
        "player": st.session_state["bb10_payload"].get("player") if (has_premium or free_result) else None,
        "free_props_enabled": free_enabled,
        "error": st.session_state["bb10_payload"].get("error", ""),
        "home": home_data,
        "player_catalog": st.session_state.get("bb10_player_catalog"),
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
        "team_recent_results": st.session_state.get("bb10_team_recent_results"),
        "centre_watch": st.session_state.get("bb10_centre_watch"),
        # This is intentionally absent for all non-admin identities.
        "admin_report": st.session_state.get("bb10_admin_report") if is_admin else None,
        "admin_backtest": st.session_state.get("bb10_admin_backtest") if is_admin else None,
        "admin_backtest_event": st.session_state.get("bb10_admin_backtest_event") if is_admin else None,
        # Never serialize premium model output into a guest's iframe.
        "premium_simulation": {
            "entitled": has_premium,
            "model_ids": simulation_model_ids,
            **simulation_results,
        },
    }
    event = COMPONENT(payload=payload, default=None, key="bb10_reference_canvas")
    if not isinstance(event, dict):
        return
    event_id = _plain(event.get("id"))
    if not event_id or event_id == st.session_state.get("bb10_last_event"):
        return
    st.session_state["bb10_last_event"] = event_id
    if event.get("type") == "display_preferences":
        # Presentation only. Bind saves to the verified identity and epoch
        # before using the event, including after a same-role account switch.
        if not has_account:
            return
        from viewer_time import read_display_preferences
        settings = read_display_preferences(event, st.session_state.get("bb10_identity_epoch", 0))
        if settings is None:
            return
        if durable_preferences:
            saved = account_display_preferences.save(settings)
            st.session_state["bb10_display_preferences_storage"] = "accountStorage" if saved else "saveFailed"
        else:
            saved = True
            st.session_state.pop("bb10_display_preferences_storage", None)
        if saved:
            st.session_state["bb10_display_preferences"] = settings
        st.session_state["bb10_display_preferences_event"] = event_id
        st.rerun()
        return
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
            st.session_state.pop("bb10_display_preferences", None)
            st.session_state.pop("bb10_display_preferences_storage", None)
            st.session_state.pop("bb10_display_preferences_event", None)
            st.session_state.pop("bb10_free_props_day", None)
            st.session_state["bb10_payload"] = {"player": None, "error": ""}
            for key in ("bb10_admin_report", "bb10_admin_report_at", "bb10_admin_backtest",
                        "bb10_admin_backtest_event", "bb10_premium_backtest"):
                st.session_state.pop(key, None)
            st.logout()
        return
    if event.get("type") == "admin_control_center":
        if current_role() == "admin":
            st.query_params["control_center"] = "1"
            st.rerun()
        return
    # The retired Simulation Lab route must never execute, even for an admin.
    if event.get("type") == "premium_sim_backtest":
        return
    if event.get("type") in ("admin_report", "admin_model_backtest"):
        # Authorization is server-owned; the epoch rejects prior-session events.
        epoch = event.get("session_epoch")
        if (not is_admin or current_role() != "admin" or type(epoch) is not int
                or epoch != st.session_state.get("bb10_identity_epoch", 0)):
            return
    if event.get("type") == "admin_report":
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
            event.get("player_ids"), st.session_state.get("bb10_player_catalog"))
        if not targets:
            return
        current = st.session_state.get("bb10_premium_player_averages") or {}
        completed = set(current.get("attempted_ids") or [])
        pending = [target for target in targets if target["id"] not in completed]
        if not pending:
            return
        # Seven at most per page, three concurrent ESPN calls. The normalized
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
    if event.get("type") == "admin_model_backtest":
        # Server-owned season, window, models and source history.
        st.session_state["bb10_admin_backtest"] = measured("backtest", backtest_for_entitled_user)
        st.session_state["bb10_admin_backtest_event"] = event_id
        st.rerun()
        return
    if event.get("type") in ("premium_sim_flow_save", "premium_sim_flow_export"):
        # Research Flow uses server-verified Admin access and existing results.
        # The browser supplies only fixture identity and the chosen variant.
        if not is_admin:
            return
        import re
        day = _plain(event.get("date"))
        game_id = _plain(event.get("game_id"))
        model_id = _plain(event.get("model_id"))
        variant = _plain(event.get("variant"))
        if (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)
                or not re.fullmatch(r"\d{1,30}", game_id)
                or model_id not in simulation_model_ids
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
                or model_id not in simulation_model_ids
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
                or model_id not in simulation_model_ids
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
        if model_id not in simulation_model_ids:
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
                        _official_injury_report)
                    _fresh_selected_team_injuries.clear()
                    _official_injury_report.clear()
                    _selected_injury_watch.clear(day, game_id)
                    _game_players.clear(day, game_id, model_id)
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
            if details.get("stale"):
                _cached_free_details.clear(leader)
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
                st.session_state["bb10_player_catalog"] = _cached_centre_player_catalog(
                    force_refresh=allowed_force)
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
                # Let the next click retry the provider under its own backoff.
                if game["state"] == "final" and details.get("stale"):
                    _cached_schedule_details_final.clear(game_id, away, home)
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
    if event.get("type") != "search":
        return
    # Only the verified session role can start analysis or reserve a Free day.
    if not has_premium and not free_enabled:
        st.session_state["bb10_payload"] = {
            "player": None,
            "error": "Player Props wymaga konta Premium. Zaloguj się w Ustawieniach.",
        }
        st.rerun()
        return
    if not has_premium:
        epoch = event.get("session_epoch")
        if type(epoch) is not int or epoch != st.session_state.get("bb10_identity_epoch"):
            return

    query = _plain(event.get("query"))
    if not query or len(query) > 280:
        message = "Zapytanie jest za długie." if query else "Wpisz zdarzenie do wyszukania."
        st.session_state["bb10_payload"] = {"player": None, "error": message}
        st.rerun()
        return

    reservation = None
    quota_url = ""
    if not has_premium:
        quota_url = account_registry.account_database_url()
        reservation = account_registry.reserve_free_props(quota_url)
        if reservation["status"] != "reserved":
            message = (
                "Dzienny limit Free wykorzystany. Kolejna analiza od 00:00 UTC."
                if reservation["status"] == "limit_reached"
                else "Darmowa analiza chwilowo niedostępna. Spróbuj ponownie."
            )
            st.session_state["bb10_payload"]["error"] = message
            st.rerun()
            return

    try:
        athlete = measured("props", _research, query)
        if reservation is not None:
            if not isinstance(athlete, dict) or not athlete.get("games"):
                raise ValueError("Brak potwierdzonych występów do analizy.")
            reserved_day = reservation["day"].isoformat()
            if reserved_day != account_registry.utc_quota_day():
                raise ValueError("Rozpoczął się nowy dzień UTC. Uruchom analizę ponownie.")
            st.session_state["bb10_free_props_day"] = reserved_day
        st.session_state["bb10_payload"] = {"player": athlete, "error": ""}
    except Exception as exc:
        expected = isinstance(exc, (ValueError, KeyError, RuntimeError, TypeError, IndexError))
        if reservation is None and not expected:
            raise
        if reservation is not None:
            account_registry.refund_failed_props(quota_url, reservation)
            st.session_state.pop("bb10_free_props_day", None)
        if expected:
            message = str(exc)[:280]
        else:
            import logging
            logging.getLogger(__name__).warning("Free Props analysis unavailable: %s", type(exc).__name__)
            message = "Nie udało się przeprowadzić analizy. Spróbuj ponownie."
        st.session_state["bb10_payload"] = {"player": None, "error": message}
    st.rerun()
