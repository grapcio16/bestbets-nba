"""Check the real Streamlit preference event without production auth or data."""
import os
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

import bestbets_custom_screen as app
from test_centre_bootstrap import SAMPLE
from viewer_time import read_display_preferences

SETTINGS = {"language": "en", "timeZone": "America/Los_Angeles", "hourCycle": "h12"}
EVENT = {"id": "display-1", "type": "display_preferences", "settings": SETTINGS, "session_epoch": 4}


class DisplayPreferencesTest(TestCase):
    def render(self, session, principal, event=None):
        component_payloads = []

        def component(**kwargs):
            component_payloads.append(kwargs["payload"])
            return event

        with (
            patch.object(app.st, "session_state", session),
            patch.object(app.st, "markdown"),
            patch.object(app.st, "rerun"),
            patch.object(app, "current_principal", return_value=principal),
            patch.object(app, "current_role", return_value="guest" if principal == "guest" else "free"),
            patch.object(app, "premium_entitled", return_value=False),
            patch.object(app, "auth_context", return_value={}),
            patch.object(app, "premium_checkout_url", return_value=""),
            patch.object(app, "_cached_brand", return_value=""),
            patch.object(app, "_safe_centre_live", return_value=SAMPLE),
            patch.object(app, "COMPONENT", side_effect=component),
            patch("usage_analytics_pilot.refresh_consent"),
            patch("usage_analytics_pilot.audience_available", return_value=False),
            patch("usage_analytics_pilot.enabled", return_value=False),
        ):
            app.main()
        return component_payloads[0]

    def test_validation_accepts_auto_and_ignores_extra_fields(self):
        auto = {"language": "", "timeZone": "", "hourCycle": ""}
        self.assertEqual(read_display_preferences({**EVENT, "settings": {**auto, "role": "admin"}}, 4), auto)
        self.assertEqual(read_display_preferences(EVENT, 4), SETTINGS)
        for value in ("../UTC", "+02:00", "Asia/NoSuchTown", None, "A" * 101):
            with self.subTest(value=value):
                settings = {**SETTINGS, "timeZone": value}
                self.assertIsNone(read_display_preferences({**EVENT, "settings": settings}, 4))
        self.assertIsNone(read_display_preferences({**EVENT, "session_epoch": True}, 1))
        self.assertIsNone(read_display_preferences({**EVENT, "settings": {**SETTINGS, "language": "fr"}}, 4))
        self.assertIsNone(read_display_preferences({**EVENT, "settings": {**SETTINGS, "hourCycle": "h99"}}, 4))

    def test_session_survives_rerun_but_is_cleared_on_identity_switch(self):
        session = {"bb10_premium_principal": "fixture-a", "bb10_identity_epoch": 4}
        self.assertIsNone(self.render(session, "fixture-a", EVENT)["display_preferences"])
        self.assertEqual(self.render(session, "fixture-a")["display_preferences"], SETTINGS)
        switched = self.render(session, "fixture-b", {**EVENT, "id": "display-stale"})
        self.assertIsNone(switched["display_preferences"])
        self.assertEqual(switched["auth"]["session_epoch"], 5)
        self.assertNotIn("bb10_display_preferences", session)

    def test_guest_event_and_logout_do_not_retain_account_preferences(self):
        session = {"bb10_premium_principal": "fixture-a", "bb10_identity_epoch": 4,
                   "bb10_display_preferences": SETTINGS}
        guest = self.render(session, "guest", {**EVENT, "session_epoch": 5})
        self.assertIsNone(guest["display_preferences"])
        self.assertNotIn("bb10_display_preferences", session)


    def test_storage_disabled_uses_session_without_database(self):
        session = {"bb10_premium_principal": "fixture-a", "bb10_identity_epoch": 4}
        with (
            patch.object(app.account_display_preferences, "enabled", return_value=False),
            patch.object(app.account_display_preferences, "load") as load,
            patch.object(app.account_display_preferences, "save") as save,
        ):
            self.render(session, "fixture-a", EVENT)
            payload = self.render(session, "fixture-a")
        self.assertEqual(payload["display_preferences"], SETTINGS)
        self.assertIsNone(payload["display_preferences_storage"])
        load.assert_not_called()
        save.assert_not_called()

    def test_store_failure_keeps_previous_selection_and_can_retry(self):
        session = {"bb10_premium_principal": "fixture-a", "bb10_identity_epoch": 4}
        fallback = {**SETTINGS, "timeZone": "UTC"}
        with (
            patch.object(app.account_display_preferences, "enabled", return_value=True),
            patch.object(app.account_display_preferences, "load", return_value=(True, fallback)),
            patch.object(app.account_display_preferences, "save", side_effect=(False, True)) as save,
        ):
            self.render(session, "fixture-a", EVENT)
            failed = self.render(session, "fixture-a", EVENT)
            self.assertEqual(failed["display_preferences"], fallback)
            self.assertEqual(failed["display_preferences_storage"], "saveFailed")
            self.assertEqual(failed["display_preferences_event"], EVENT["id"])
            save.assert_called_once_with(SETTINGS)
            self.render(session, "fixture-a", {**EVENT, "id": "display-retried"})
            retried = self.render(session, "fixture-a")
        self.assertEqual(retried["display_preferences"], SETTINGS)
        self.assertEqual(retried["display_preferences_storage"], "accountStorage")
        self.assertEqual(retried["display_preferences_event"], "display-retried")

    def test_read_failure_does_not_fall_back_to_another_account(self):
        session = {"bb10_premium_principal": "fixture-a", "bb10_identity_epoch": 4,
                   "bb10_display_preferences": SETTINGS, "bb10_display_preferences_storage": "accountStorage",
                   "bb10_display_preferences_event": "old"}
        with (
            patch.object(app.account_display_preferences, "enabled", return_value=True),
            patch.object(app.account_display_preferences, "load", return_value=(False, None)) as load,
            patch.object(app.account_display_preferences, "save") as save,
        ):
            payload = self.render(session, "fixture-b", EVENT)
            self.render(session, "fixture-b")
        self.assertIsNone(payload["display_preferences"])
        self.assertIsNone(payload["display_preferences_event"])
        self.assertEqual(payload["display_preferences_storage"], "storageUnavailable")
        load.assert_called_once()
        save.assert_not_called()

    @skipUnless(os.environ.get("HOOPZARO_TEST_ACCOUNT_DB"), "isolated PostgreSQL test DB required")
    def test_durable_round_trip_new_session_identity_isolation_and_deletion(self):
        import psycopg

        principal_a, principal_b = (f"fixture|{uuid4()}" for _ in range(2))
        db_url = os.environ["HOOPZARO_TEST_ACCOUNT_DB"]
        hmac_key = "fixture-key-used-only-in-display-tests"
        account_id = app.account_registry.pseudonymous_id(principal_a, hmac_key)
        with (
            patch.dict(os.environ, {
                "HOOPZARO_ACCOUNT_DATABASE_URL": db_url,
                "HOOPZARO_ACCOUNT_HMAC_KEY": hmac_key,
                "HOOPZARO_ACCOUNT_REGISTRY_ENABLED": "true",
                "HOOPZARO_ACCOUNT_DISPLAY_PREFERENCES_ENABLED": "true",
                "HOOPZARO_FREE_PROPS_ENABLED": "false",
            }),
            patch("access_control.current_role", return_value="free"),
            patch("access_control.current_principal", return_value=principal_a) as identity,
        ):
            first = {"bb10_premium_principal": principal_a, "bb10_identity_epoch": 4}
            self.assertIsNone(self.render(first, principal_a, EVENT)["display_preferences"])
            second = {}
            self.assertEqual(self.render(second, principal_a)["display_preferences"], SETTINGS)
            identity.return_value = principal_b
            old = {**EVENT, "id": "from-another-account", "session_epoch": 1}
            switched = self.render(second, principal_b, old)
            self.assertIsNone(switched["display_preferences"])
            self.assertIsNone(self.render({}, principal_b)["display_preferences"])
            with psycopg.connect(db_url) as conn:
                self.assertEqual(conn.execute(
                    "SELECT count(*) FROM hoopzaro_props_daily WHERE account_id = %s", (account_id,),
                ).fetchone(), (0,))
                conn.execute("DELETE FROM hoopzaro_accounts WHERE account_id = %s", (account_id,))
                self.assertIsNone(conn.execute(
                    "SELECT 1 FROM hoopzaro_account_display_preferences WHERE account_id = %s", (account_id,),
                ).fetchone())
            identity.return_value = principal_a
            self.assertIsNone(self.render({}, principal_a)["display_preferences"])
