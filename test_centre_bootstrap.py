"""Regression: first Streamlit render ALREADY contains home data.

This specifically covers the previously untested dropped-home_data event:
the initial iframe must never depend on a setComponentValue round trip.
"""
import unittest
from unittest.mock import patch
import bestbets_custom_screen as module

SAMPLE = {
    "games":[], "all_games":[], "ticker":[], "finals":[],
    "form":[], "players":[], "source":"test-only",
    "as_of":"test","fetched_at":"test","coverage":"fixture",
    "error":"Upstream unavailable (mock only)"
}


class InitialHomePayloadTest(unittest.TestCase):
    def test_initial_component_render_has_complete_home_snapshot(self):
        sent=[]
        session={}
        def component(**kwargs):
            sent.append(kwargs)
            return None
        with patch.object(module.st,"session_state",session),\
             patch.object(module.st,"markdown"),\
             patch.object(module,"_cached_brand",return_value=""),\
             patch.object(module,"_safe_centre_live",return_value=SAMPLE),\
             patch.object(module,"COMPONENT",side_effect=component):
            module.main()
        self.assertEqual(len(sent),1)
        home=sent[0]["payload"]["home"]
        self.assertEqual({k:home[k] for k in SAMPLE},SAMPLE)
        self.assertEqual(home.get("calendar_extras"),{})
        self.assertIsNone(home.get("calendar_requested_day"))
        self.assertEqual(session["bb10_centre_data"],SAMPLE)
        self.assertIn("bb10_centre_last_at",session)

    def test_paid_player_props_never_cross_account_boundaries(self):
        for principal, entitled, role in [
            ("account-B", True, "premium"), ("guest", False, "guest"),
            ("account-B", True, "admin"),
        ]:
            with self.subTest(next_principal=principal):
                session={
                    "bb10_premium_principal":"account-A",
                    "bb10_identity_epoch":7,
                    "bb10_payload":{"player":{"name":"Private analysis for A"},"error":""},
                    "bb10_premium_game":{"model_id":"research_form_v74","flow":{"private":"A"}},
                    "bb10_premium_flow_saves":[{"private":"A"}],
                    "bb10_premium_flow_saved":{"model_id":"research_form_v74","private":"A"},
                    "bb10_premium_flow_pdf":{"model_id":"research_form_v74","private":"A"},
                    "bb10_premium_players":{"private":"A"},
                    "bb10_premium_player_averages":{"private":"A"},
                    "bb10_premium_team_analytics":{"private":"A"},
                    "bb10_admin_report":{"private":"A"},
                }
                sent=[]
                with patch.object(module.st,"session_state",session),\
                     patch.object(module.st,"markdown"),\
                     patch.object(module,"current_principal",return_value=principal),\
                     patch.object(module,"premium_entitled",return_value=entitled),\
                     patch.object(module,"current_role",return_value=role),\
                     patch.object(module,"auth_context",return_value={"role":role}),\
                     patch.object(module,"_cached_brand",return_value=""),\
                     patch.object(module,"_safe_centre_live",return_value=SAMPLE),\
                     patch.object(module,"_cached_admin_tracker_snapshot",return_value={}),\
                     patch.object(module,"COMPONENT",side_effect=lambda **kwargs: sent.append(kwargs)):
                    module.main()
                self.assertEqual(session["bb10_payload"],{"player":None,"error":""})
                self.assertEqual(session["bb10_identity_epoch"],8)
                self.assertEqual(session["bb10_premium_principal"],principal)
                self.assertEqual(sent[0]["payload"]["auth"]["session_epoch"],8)
                self.assertIsNone(sent[0]["payload"]["player"])
                self.assertIsNone(sent[0]["payload"]["premium_simulation"]["game"])
                self.assertIsNone(sent[0]["payload"]["premium_simulation"]["players"])
                self.assertIsNone(sent[0]["payload"]["premium_simulation"]["flow_saved"])
                self.assertIsNone(sent[0]["payload"]["premium_simulation"]["flow_pdf"])
                self.assertNotIn("bb10_premium_flow_saves",session)
                self.assertIsNone(sent[0]["payload"]["premium_player_averages"])
                self.assertIsNone(sent[0]["payload"]["premium_team_analytics"])
                self.assertIsNone(sent[0]["payload"]["admin_report"])

    def test_entitlement_revocation_scrubs_props_even_without_account_change(self):
        session={
            "bb10_premium_principal":"account-A", "bb10_identity_epoch":3,
            "bb10_payload":{"player":{"name":"Former paid result"},"error":""},
        }
        sent=[]
        with patch.object(module.st,"session_state",session),\
             patch.object(module.st,"markdown"),\
             patch.object(module,"current_principal",return_value="account-A"),\
             patch.object(module,"premium_entitled",return_value=False),\
             patch.object(module,"current_role",return_value="free"),\
             patch.object(module,"auth_context",return_value={"role":"free"}),\
             patch.object(module,"_cached_brand",return_value=""),\
             patch.object(module,"_safe_centre_live",return_value=SAMPLE),\
             patch.object(module,"COMPONENT",side_effect=lambda **kwargs: sent.append(kwargs)):
            module.main()
        self.assertIsNone(sent[0]["payload"]["player"])
        self.assertIsNone(session["bb10_payload"]["player"])
        self.assertEqual(session["bb10_identity_epoch"],3)

    def test_premium_result_survives_an_unrelated_refresh_for_same_account(self):
        player={"name":"Current premium result"}
        session={
            "bb10_premium_principal":"account-A", "bb10_identity_epoch":3,
            "bb10_props_role":"premium",
            "bb10_payload":{"player":player,"error":""},
        }
        sent=[]
        with patch.object(module.st,"session_state",session),\
             patch.object(module.st,"markdown"),\
             patch.object(module,"current_principal",return_value="account-A"),\
             patch.object(module,"premium_entitled",return_value=True),\
             patch.object(module,"current_role",return_value="premium"),\
             patch.object(module,"auth_context",return_value={"role":"premium"}),\
             patch.object(module,"_cached_brand",return_value=""),\
             patch.object(module,"_safe_centre_live",return_value=SAMPLE),\
             patch.object(module,"COMPONENT",side_effect=lambda **kwargs: sent.append(kwargs)):
            module.main()
        self.assertEqual(sent[0]["payload"]["player"],player)
        self.assertEqual(session["bb10_identity_epoch"],3)

    def test_premium_session_keeps_v75_and_discards_prior_admin_results(self):
        stable = {"model_id": "research_context_v75"}
        research = {"model_id": "research_form_v74"}
        fields = {
            "game": "bb10_premium_game", "players": "bb10_premium_players",
            "scenario": "bb10_premium_scenario", "minute_scenario": "bb10_premium_minute_scenario",
            "flow_saved": "bb10_premium_flow_saved", "flow_pdf": "bb10_premium_flow_pdf",
        }
        session = {
            "bb10_premium_principal": "account-A",
            "bb10_scenario_evidence_schema": 5,
            **dict.fromkeys(fields.values(), research),
            "bb10_premium_game": stable,
            "bb10_premium_flow_saves": [stable, research],
            "bb10_premium_backtest": {"models": [research]},
        }
        events = [
            "premium_sim_game", "premium_sim_players", "premium_sim_scenario",
            "premium_sim_player_minutes", "premium_sim_flow_save",
            "premium_sim_flow_export", "premium_sim_backtest", "admin_model_backtest",
        ]
        with (
            patch.object(module.st, "session_state", session),
            patch.object(module.st, "markdown"),
            patch.object(module.st, "rerun") as rerun,
            patch.object(module, "current_principal", return_value="account-A"),
            patch.object(module, "premium_entitled", return_value=True),
            patch.object(module, "current_role", return_value="premium"),
            patch.object(module, "auth_context", return_value={"role": "premium"}),
            patch.object(module, "_cached_brand", return_value=""),
            patch.object(module, "_safe_centre_live", return_value=SAMPLE),
            patch.object(module, "_cached_admin_tracker_snapshot") as tracker,
            patch.object(module, "COMPONENT") as component,
            patch.object(module, "simulation_for_entitled_user") as simulation,
            patch.object(module, "scenario_for_entitled_user") as scenario,
            patch.object(module, "player_minutes_scenario_for_entitled_user") as minutes,
            patch.object(module, "backtest_for_entitled_user") as backtest,
        ):
            for index, event in enumerate(events):
                with self.subTest(event=event):
                    component.return_value = {
                        "type": event, "id": str(index), "model_id": "research_form_v74",
                        "date": "2026-12-06", "game_id": "401123456", "variant": "base",
                        "player_name": "Sample Starter", "team": "BOS", "minute_delta": 1,
                        "pace_pct": 1, "role": "admin",
                    }
                    module.main()
                    payload = component.call_args.kwargs["payload"]["premium_simulation"]
                    self.assertEqual(payload["model_ids"], ("research_context_v75",))
                    self.assertEqual(payload["game"], stable)
                    for key in fields.keys() - {"game"}:
                        self.assertIsNone(payload[key], key)
                    self.assertNotIn("backtest", payload)
                    self.assertNotIn("tracker_snapshot", payload)
                    self.assertIsNone(component.call_args.kwargs["payload"]["admin_backtest"])
            for handler in (tracker, simulation, scenario, minutes, backtest, rerun):
                handler.assert_not_called()
        self.assertNotIn("bb10_premium_flow_saves", session)

    def test_only_admin_receives_flow_or_can_save_and_export_it(self):
        model = "research_context_v75"
        identity = {"date": "2026-12-06", "game_id": "401123456", "model_id": model}
        flow = {"available": True, "n_sims": 5000}
        summary = {"away_points": 111, "home_points": 109}
        distribution = {"score_counts": {"220": 5000}}
        game = {
            **identity, **summary, "flow": flow, "away": "BOS", "home": "NYK",
            "distributions": {"match": distribution},
        }
        scenario = {
            **identity, "scenario": summary, "baseline_flow": flow, "scenario_flow": flow,
            "scenario_distribution": distribution,
        }
        saved = {**identity, "variant": "base"}
        for role in ("admin", "premium", "free", "guest"):
            with self.subTest(role=role):
                admin = role == "admin"
                entitled = role in ("admin", "premium")
                session = {
                    "bb10_premium_principal": "account-A",
                    "bb10_scenario_evidence_schema": 5,
                    "bb10_premium_game": game,
                    "bb10_premium_scenario": scenario,
                    "bb10_premium_flow_saves": [saved],
                    "bb10_premium_flow_saved": saved,
                    "bb10_premium_flow_pdf": {**saved, "content_base64": "sample"},
                }
                with (
                    patch.object(module.st, "session_state", session),
                    patch.object(module.st, "markdown"),
                    patch.object(module.st, "rerun") as rerun,
                    patch.object(module, "current_principal", return_value="account-A"),
                    patch.object(module, "current_role", return_value=role),
                    patch.object(module, "auth_context", return_value={"role": role}),
                    patch.object(module, "premium_entitled", return_value=entitled),
                    patch.object(module, "_cached_brand", return_value=""),
                    patch.object(module, "_safe_centre_live", return_value=SAMPLE),
                    patch.object(module, "_cached_admin_tracker_snapshot", return_value={"fixture": True}),
                    patch.object(module.account_display_preferences, "enabled", return_value=False),
                    patch("usage_analytics_pilot.refresh_consent"),
                    patch("usage_analytics_pilot.enabled", return_value=False),
                    patch("usage_analytics_pilot.audience_available", return_value=False),
                    patch("flow_report.build_flow_pdf", return_value=b"fixture-pdf") as export,
                    patch.object(module, "COMPONENT") as component,
                ):
                    for variant in ("base", "scenario"):
                        for action in ("save", "export"):
                            component.return_value = {
                                **identity, "type": "premium_sim_flow_" + action,
                                "variant": variant, "id": action + "-" + variant,
                            }
                            module.main()
                            packet = component.call_args.kwargs["payload"]["premium_simulation"]
                            if admin:
                                self.assertEqual(packet["game"]["flow"], flow)
                                self.assertEqual(packet["scenario"]["baseline_flow"], flow)
                                self.assertEqual(packet["scenario"]["scenario_flow"], flow)
                                self.assertIsNotNone(packet["flow_saved"])
                                self.assertIsNotNone(packet["flow_pdf"])
                                self.assertNotIn("tracker_snapshot", packet)
                            elif entitled:
                                self.assertEqual(packet["game"]["distributions"]["match"], distribution)
                                self.assertEqual(packet["scenario"]["scenario_distribution"], distribution)
                                self.assertNotIn("flow", packet["game"])
                                self.assertNotIn("baseline_flow", packet["scenario"])
                                self.assertNotIn("scenario_flow", packet["scenario"])
                            else:
                                self.assertIsNone(packet["game"])
                                self.assertIsNone(packet["scenario"])
                            if not admin:
                                self.assertIsNone(packet["flow_saved"], "flow_saved")
                                self.assertIsNone(packet["flow_pdf"], "flow_pdf")
                                self.assertNotIn("tracker_snapshot", packet)
                    self.assertEqual(export.call_count, 2 if admin else 0)
                    self.assertEqual(rerun.call_count, 4 if admin else 0)
                    self.assertEqual("bb10_premium_flow_saves" in session, admin)
                    self.assertEqual("bb10_premium_flow_pdf" in session, admin)
                    if admin:
                        self.assertEqual({record["variant"] for record in session["bb10_premium_flow_saves"]},
                                         {"base", "scenario"})
                    self.assertIn("flow", game)
                    self.assertIn("scenario_flow", scenario)

    def test_admin_reports_reject_prior_session_events_and_clear_on_role_loss(self):
        session = {
            "bb10_premium_principal": "account-A", "bb10_identity_epoch": 7,
            "bb10_props_role": "admin", "bb10_admin_report": {"private": "A"},
            "bb10_admin_report_at": 1.0, "bb10_premium_backtest": {"legacy": "A"},
            "bb10_admin_backtest": {"private": "A"},
            "bb10_admin_backtest_event": "old-request",
        }
        def run(role, principal="account-A", event=None):
            sent = []
            def component(**kwargs):
                sent.append(kwargs["payload"])
                return event
            with (
                patch.object(module.st, "session_state", session),
                patch.object(module.st, "markdown"),
                patch.object(module.st, "rerun"),
                patch.object(module, "current_principal", return_value=principal),
                patch.object(module, "current_role", return_value=role),
                patch.object(module, "premium_entitled", return_value=role in ("admin", "premium")),
                patch.object(module, "auth_context", return_value={"role": role}),
                patch.object(module, "_cached_brand", return_value=""),
                patch.object(module, "_safe_centre_live", return_value=SAMPLE),
                patch.object(module, "_cached_admin_tracker_snapshot") as snapshot,
                patch.object(module, "COMPONENT", side_effect=component),
                patch.object(module, "backtest_for_entitled_user", return_value={"test": True}) as backtest,
                patch("tracker_storage.tracker_backend", return_value={"remote": False}) as tracker,
                patch("usage_analytics_pilot.enabled", return_value=False),
                patch("usage_analytics_pilot.refresh_consent"),
                patch("usage_analytics_pilot.audience_available", return_value=False),
            ):
                module.main()
            snapshot.assert_not_called()
            self.assertNotIn("backtest", sent[0]["premium_simulation"])
            self.assertNotIn("tracker_snapshot", sent[0]["premium_simulation"])
            return sent[0], backtest, tracker

        packet, backtest, tracker = run("premium", event={
            "id": "downgrade", "type": "admin_report", "session_epoch": 7, "role": "admin",
        })
        self.assertEqual(packet["auth"]["session_epoch"], 8)
        self.assertIsNone(packet["admin_report"])
        self.assertIsNone(packet["admin_backtest"])
        self.assertIsNone(packet["admin_backtest_event"])
        for key in ("bb10_admin_report", "bb10_admin_report_at", "bb10_premium_backtest",
                    "bb10_admin_backtest", "bb10_admin_backtest_event"):
            self.assertNotIn(key, session)
        backtest.assert_not_called()
        tracker.assert_not_called()

        for index, (action, epoch) in enumerate((
            ("admin_report", 7), ("admin_model_backtest", 8),
            ("admin_report", True), ("admin_model_backtest", "9"),
            ("admin_report", None), ("premium_sim_backtest", 9),
        )):
            packet, backtest, tracker = run("admin", event={
                "id": "stale-"+str(index), "type": action, "session_epoch": epoch,
            })
            self.assertEqual(packet["auth"]["session_epoch"], 9)
            self.assertIsNone(packet["admin_report"])
            backtest.assert_not_called()
            tracker.assert_not_called()

        _, backtest, tracker = run("admin", event={
            "id": "fresh-report", "type": "admin_report", "session_epoch": 9,
        })
        backtest.assert_not_called()
        tracker.assert_called_once_with()
        _, backtest, tracker = run("admin", event={
            "id": "fresh-backtest", "type": "admin_model_backtest", "session_epoch": 9,
        })
        backtest.assert_called_once_with()
        tracker.assert_not_called()
        self.assertEqual(session["bb10_admin_backtest"], {"test": True})
        self.assertEqual(session["bb10_admin_backtest_event"], "fresh-backtest")
        packet, backtest, tracker = run("admin")
        self.assertEqual(packet["admin_backtest"], {"test": True})
        self.assertEqual(packet["admin_backtest_event"], "fresh-backtest")
        backtest.assert_not_called()
        tracker.assert_not_called()
        packet, backtest, tracker = run("admin", principal="account-B", event={
            "id": "old-account-request", "type": "admin_model_backtest", "session_epoch": 9,
        })
        self.assertEqual(packet["auth"]["session_epoch"], 10)
        self.assertIsNone(packet["admin_backtest"])
        self.assertIsNone(packet["admin_backtest_event"])
        backtest.assert_not_called()
        tracker.assert_not_called()

    def test_centre_failures_have_visible_nonloading_state(self):
        with patch.object(module,"_cached_centre_live",side_effect=TimeoutError("network simulation")):
            status=module._safe_centre_live()
        self.assertIsInstance(status,dict)
        self.assertEqual(status["games"],[])
        self.assertEqual(status["players"],[])
        self.assertIn("Nie udało się",status["error"])

    def test_bad_source_shape_does_not_leave_spinner(self):
        with patch.object(module,"_cached_centre_live",return_value=None):
            result=module._safe_centre_live()
        self.assertIn("error",result)
        self.assertEqual(result["ticker"],[])


if __name__=="__main__":
    unittest.main()
