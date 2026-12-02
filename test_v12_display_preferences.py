"""Check the real Streamlit preference event without production auth or data."""
from unittest import TestCase
from unittest.mock import patch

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
