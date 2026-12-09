"""Exercise the production component handler with an isolated quota store."""
from contextlib import ExitStack
from datetime import date
import os
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch
from uuid import uuid4

import pandas as pd

import account_registry
import bestbets_custom_screen as app
from test_centre_bootstrap import SAMPLE

QUERY = "Test Athlete over 10.5 points"
ATHLETE = {"name": "Test Athlete", "games": [{"PTS": 16}]}
TODAY = "2026-12-02"


def session(principal, role="free"):
    return {
        "bb10_premium_principal": principal,
        "bb10_props_role": role,
        "bb10_identity_epoch": 4,
    }


def search(**fields):
    return {"id": str(uuid4()), "type": "search", "query": QUERY, "session_epoch": 4, **fields}


def render(state, principal, role="free", event=None, research=None):
    packets = []

    def component(**kwargs):
        packets.append(kwargs["payload"])
        return event

    replacements = {
        "current_principal": principal,
        "current_role": role,
        "premium_entitled": role in ("premium", "admin"),
        "auth_context": {"role": role},
        "premium_checkout_url": "",
        "_cached_brand": "",
        "_safe_centre_live": SAMPLE,
        "_cached_admin_tracker_snapshot": {},
    }
    with ExitStack() as stack:
        for name, value in replacements.items():
            stack.enter_context(patch.object(app, name, return_value=value))
        stack.enter_context(patch("access_control.current_role", return_value=role))
        stack.enter_context(patch("access_control.current_principal", return_value=principal))
        stack.enter_context(patch.object(app.st, "session_state", state))
        stack.enter_context(patch.object(app.st, "markdown"))
        stack.enter_context(patch.object(app.st, "rerun"))
        stack.enter_context(patch.object(app, "COMPONENT", side_effect=component))
        stack.enter_context(patch.object(app, "_research", research or Mock(return_value=ATHLETE)))
        stack.enter_context(patch("usage_analytics_pilot.refresh_consent"))
        stack.enter_context(patch("usage_analytics_pilot.audience_available", return_value=False))
        stack.enter_context(patch("usage_analytics_pilot.enabled", return_value=False))
        stack.enter_context(patch("usage_analytics_pilot.measured", side_effect=lambda _, fn, arg: fn(arg)))
        app.main()
    return packets[0]


class PropsFixtureTimeTest(TestCase):
    def test_research_serializes_only_a_confirmed_utc_start(self):
        proposals = pd.DataFrame([{"Dopasowanie": "exact"}])
        player = pd.DataFrame([{"Zawodnik": "Test Athlete", "Drużyna": "BOS",
                                "Występy sezon": 1, "Linia": 10.5}])
        history = pd.DataFrame([{"GAME_DATE": "2026-10-24", "PTS": 16}])
        fixture = {"start_utc": pd.Timestamp("2026-10-25T01:30:00Z"),
                   "game_id": "40100001", "provider": "ESPN", "opponent": "UTA", "venue": "home"}
        expected_fixture = {**fixture, "start_utc": "2026-10-25T01:30:00+00:00",
                            "simulation_game_id": "40100001"}
        with ExitStack() as stack:
            stack.enter_context(patch("prop_search.parse_prop_batch", return_value=([{}], [])))
            stack.enter_context(patch("screenshot_ui._safe_catalog", return_value=(proposals, {})))
            stack.enter_context(patch("mvp_prop_ui._match_proposals", return_value=proposals))
            research = stack.enter_context(patch("mvp_prop_ui._run_research"))
            stack.enter_context(patch("mvp_app._zone", return_value="Europe/Warsaw"))
            stack.enter_context(patch.object(app, "premium_entitled", return_value=False))
            stack.enter_context(patch.object(app.st, "session_state", {}))
            stack.enter_context(patch("season_props.clean_player_season", return_value=history))
            stack.enter_context(patch("team_logos.logo_data_uri", return_value=""))
            for event, expected, legacy in (
                (fixture, expected_fixture, "25.10 02:30"),
                ({**fixture, "provider": None}, None, ""),
                ({**fixture, "provider": "NBA CDN"}, {**expected_fixture, "provider": "NBA CDN", "simulation_game_id": None}, "25.10 02:30"),
                ({**fixture, "ambiguous": True}, None, ""),
                ({"start_utc": "invalid"}, None, ""),
                (None, None, ""),
            ):
                with self.subTest(event=event):
                    research.return_value = (player, {}, {"BOS": event}, [])
                    result = app._research(QUERY)
                    self.assertEqual(result["next_fixture"], expected)
                    self.assertEqual(result["next_game"], legacy)
                    self.assertEqual(result["matchup_context"], {})
                    self.assertFalse(research.call_args.kwargs["include_matchup_context"])


class FreePropsComponentTest(TestCase):
    def setUp(self):
        self.principal = "fixture-issuer|fixture-account"
        self.state = session(self.principal)

    def test_disabled_guest_and_paid_roles_do_not_touch_quota(self):
        with patch.object(account_registry, "reserve_free_props") as reserve:
            with patch.object(account_registry, "free_props_enabled", return_value=False):
                research = Mock()
                self.assertFalse(render(self.state, self.principal, event=search(), research=research)["free_props_enabled"])
                research.assert_not_called()
            with patch.object(account_registry, "free_props_enabled", return_value=True):
                for role in ("guest", "premium", "admin"):
                    research = Mock(return_value=ATHLETE)
                    principal = "guest" if role == "guest" else self.principal
                    packet = render(session(principal, role), principal, role, search(), research)
                    self.assertFalse(packet["free_props_enabled"])
                    if role == "guest":
                        research.assert_not_called()
                    else:
                        research.assert_called_once_with(QUERY)
            reserve.assert_not_called()

    def test_navigation_invalid_query_and_old_epoch_do_not_reserve(self):
        with (patch.object(account_registry, "free_props_enabled", return_value=True),
              patch.object(account_registry, "reserve_free_props") as reserve):
            for event in (None, search(type="route"), search(query=""), search(query="x"*281),
                          search(session_epoch=None), search(session_epoch=3), search(session_epoch=True)):
                with self.subTest(event=event):
                    research = Mock()
                    render(self.state, self.principal, event=event, research=research)
                    research.assert_not_called()
            reserve.assert_not_called()

    def test_success_in_progress_at_midnight_is_refunded_before_exposure(self):
        reservation = {"status": "reserved", "day": date.fromisoformat(TODAY), "token": uuid4()}
        with (patch.object(account_registry, "free_props_enabled", return_value=True),
              patch.object(account_registry, "account_database_url", return_value="fixture"),
              patch.object(account_registry, "utc_quota_day", side_effect=[TODAY, "2026-12-03"]),
              patch.object(account_registry, "reserve_free_props", return_value=reservation),
              patch.object(account_registry, "refund_failed_props") as refund):
            render(self.state, self.principal, event=search())
        refund.assert_called_once_with("fixture", reservation)
        self.assertIsNone(self.state["bb10_payload"]["player"])
        self.assertIn("nowy dzień UTC", self.state["bb10_payload"]["error"])
        self.assertNotIn("bb10_free_props_day", self.state)

    def test_previous_day_and_identity_cannot_render_free_output(self):
        cached = {"bb10_payload": {"player": ATHLETE, "error": ""}, "bb10_free_props_day": TODAY}
        with (patch.object(account_registry, "free_props_enabled", return_value=True),
              patch.object(account_registry, "utc_quota_day", return_value=TODAY)):
            self.assertEqual(render({**self.state, **cached}, self.principal)["player"], ATHLETE)
            switched = render({**self.state, **cached}, "fixture-issuer|another-account")
            self.assertIsNone(switched["player"])
            self.assertEqual(switched["auth"]["session_epoch"], 5)
            self.assertIsNone(render({**self.state, **cached}, self.principal, "guest")["player"])
            unclassified = {**self.state, **cached}
            unclassified.pop("bb10_props_role")
            self.assertIsNone(render(unclassified, self.principal)["player"])
        with (patch.object(account_registry, "free_props_enabled", return_value=True),
              patch.object(account_registry, "utc_quota_day", return_value="2026-12-03")):
            self.assertIsNone(render({**self.state, **cached}, self.principal)["player"])

    def test_postgres_unavailability_does_not_fallback_to_session_quota(self):
        research = Mock()
        with (patch.object(account_registry, "free_props_enabled", return_value=True),
              patch.object(account_registry, "account_database_url", return_value=""),
              patch.object(account_registry, "_connect", side_effect=OSError("isolated failure"))):
            render(self.state, self.principal, event=search(), research=research)
        research.assert_not_called()
        self.assertIn("chwilowo niedostępna", self.state["bb10_payload"]["error"])


@skipUnless(os.environ.get("HOOPZARO_TEST_ACCOUNT_DB"), "isolated test database required")
class FreePropsPostgresTest(TestCase):
    def test_failed_request_and_two_sessions_share_one_utc_day(self):
        principal = f"fixture-issuer|{uuid4()}"
        first = session(principal)
        second = session(principal)
        changed_timezone = {"language": "en", "timeZone": "Pacific/Auckland", "hourCycle": "h12"}
        second["bb10_display_preferences"] = changed_timezone
        with patch.dict(os.environ, {
            "HOOPZARO_ACCOUNT_DATABASE_URL": os.environ["HOOPZARO_TEST_ACCOUNT_DB"],
            "HOOPZARO_ACCOUNT_HMAC_KEY": "fixture-key-unused-outside-account-qa",
            "HOOPZARO_ACCOUNT_REGISTRY_ENABLED": "true",
            "HOOPZARO_FREE_PROPS_ENABLED": "true",
        }):
            failed = Mock(side_effect=TimeoutError("fixture only"))
            render(first, principal, event=search(), research=failed)
            self.assertIsNone(first["bb10_payload"]["player"])
            self.assertIn("Spróbuj ponownie", first["bb10_payload"]["error"])

            render(second, principal, event=search())
            self.assertEqual(second["bb10_free_props_day"], account_registry.utc_quota_day())
            self.assertEqual(render(second, principal)["player"], ATHLETE)
            blocked = Mock()
            render(first, principal, event=search(), research=blocked)
            blocked.assert_not_called()
            self.assertIn("00:00 UTC", first["bb10_payload"]["error"])
            self.assertIsNone(render(first, principal)["player"])

            other = f"fixture-issuer|{uuid4()}"
            independent = session(other)
            render(independent, other, event=search())
            self.assertEqual(render(independent, other)["player"], ATHLETE)
