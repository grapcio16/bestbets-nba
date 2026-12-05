"""Combine prior public team observations and official report facts offline."""
from copy import deepcopy
from unittest import TestCase

from player_intelligence.report_identity import (
    audit_game_day_eligibility, audit_status_observations, latest_status_observations,
)
from test_player_intelligence_nba_roster_page import AWAY, HOME, CUTOFF, GAME, TIP, html, observe, team_page


def listings(*, ambiguous=False):
    den, den_team = team_page(AWAY)
    phi, phi_team = team_page(HOME)
    den_team["roster"][0]["PLAYER"] = "Dén Player"
    den_team["roster"][1]["PLAYER"] = "Dén Player" if ambiguous else "Reserve Player"
    phi_team["roster"][0]["PLAYER"] = "Phi Player"
    return observe(AWAY, den), observe(HOME, phi)


def report():
    common = {"matchup": "DEN@PHI", "game_date": "12/02/2026"}
    return {
        "url": "https://ak-static.cms.nba.com/referee/injury/Injury-Report_2026-12-02_12_15PM.pdf",
        "published_at": "2026-12-02T17:15:00Z", "captured_at": "2026-12-02T17:16:00Z",
        "sha256": "a" * 64,
        "rows": [{**common, "team": "DEN", "player": "Player, DéN", "status": "Out"},
                 {**common, "team": "PHI", "player": "Phi Player", "status": "Questionable"}],
    }


def evaluate(source, *, asof=CUTOFF, observations=None):
    first, second = observations or listings()
    return audit_status_observations(first=first, second=second, report=source, asof=asof)


class StatusObservationTests(TestCase):
    def test_attaches_explicit_rows_using_et_game_date_and_keeps_omissions_unknown(self):
        source = report()
        source["rows"].append({**source["rows"][0], "game_date": "12/03/2026"})
        source["rows"].append({**source["rows"][0], "matchup": "DEN@BOS"})
        result = evaluate(source)
        self.assertEqual([(r["team"], r["status"]) for r in result["status_observations"]],
                         [("DEN", "out"), ("PHI", "questionable")])
        self.assertEqual({team: len(ids) for team, ids in result["unobserved_player_ids"].items()},
                         {"DEN": 4, "PHI": 4})
        self.assertTrue(result["report"]["evidence_ref"].endswith(source["sha256"]))
        self.assertFalse(result["ready_for_snapshot"])

    def test_drops_only_ambiguous_unmatched_or_duplicated_rows(self):
        source = report()
        source["rows"].append({**source["rows"][0], "player": "DénPlayer"})
        result = evaluate(source, observations=listings(ambiguous=True))
        self.assertEqual([r["reason"] for r in result["unresolved_report_rows"]],
                         ["ambiguous_name", "name_not_matched"])
        self.assertEqual([r["team"] for r in result["status_observations"]], ["PHI"])
        repeated = deepcopy(source)
        repeated["rows"].append({**source["rows"][1], "status": "Available"})
        result = evaluate(repeated)
        self.assertEqual([r["reason"] for r in result["unresolved_report_rows"]],
                         ["duplicate_player", "name_not_matched", "duplicate_player"])
        self.assertEqual([r["team"] for r in result["status_observations"]], ["DEN"])

    def test_wrong_publication_wrong_source_or_invalid_digest_rejected(self):
        for key, value in (("published_at", "2026-12-02T17:00:00Z"), ("sha256", "invalid"),
                           ("url", "https://example.invalid/Injury-Report_2026-12-02_12_15PM.pdf")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "invalid official NBA report"):
                evaluate({**report(), key: value})

    def test_returned_partial_evidence_never_uses_later_observations(self):
        source = report()
        with self.assertRaisesRegex(ValueError, "after cutoff"):
            evaluate(source, asof="2026-12-02T17:15:30Z")
        with self.assertRaisesRegex(ValueError, "reported after|stale or after"):
            evaluate({**source, "captured_at": "2026-12-02T17:14:00Z"})
        with self.assertRaisesRegex(ValueError, "after report publication"):
            evaluate(source, observations=(observe(AWAY, observed="2026-12-02T17:15:05Z"), observe(HOME)))

    def test_no_named_rows_do_not_affirm_availability(self):
        result = evaluate({**report(), "rows": []})
        self.assertEqual(result["status_observations"], [])
        self.assertEqual({team: len(ids) for team, ids in result["unobserved_player_ids"].items()},
                         {"DEN": 5, "PHI": 5})
        self.assertFalse(result["ready_for_snapshot"])


def latest(reports, *, asof=CUTOFF):
    first, second = listings()
    return latest_status_observations(first=first, second=second, reports=reports, asof=asof)


class LatestStatusObservationTests(TestCase):
    def test_late_receipt_cannot_change_earlier_cutoff(self):
        old = report()
        newer = {**old, "url": old["url"].replace("12_15PM", "12_45PM"),
                 "published_at": "2026-12-02T17:45Z", "captured_at": "2026-12-02T18:01Z",
                 "sha256": "b" * 64, "rows": [{**old["rows"][0], "status": "Available"}]}
        before = latest([newer, old])
        self.assertEqual(before, latest([old]))
        after = latest([old, newer], asof="2026-12-02T18:03Z")
        self.assertEqual(after["audit"]["status_observations"],
                         [{**before["audit"]["status_observations"][0], "status": "available"}])
        self.assertEqual(len(after["audit"]["unobserved_player_ids"]["PHI"]), 5)

    def test_reports_unavailable_at_cutoff_do_not_affirm_availability(self):
        result = latest([report()], asof="2026-12-02T17:15:59Z")
        self.assertEqual(result["state"], "no_report_at_cutoff")
        self.assertIsNone(result["audit"])
        self.assertEqual(result["fixture"]["home"], "PHI")

    def test_earliest_matching_capture_preserves_provenance(self):
        original = report()
        repeat = {**original, "captured_at": "2026-12-02T17:57Z"}
        self.assertEqual(latest([repeat, original]), latest([original]))

    def test_conflicting_captures_never_override_each_other(self):
        original = report()
        conflict = {**original, "captured_at": "2026-12-02T17:57Z", "sha256": "b" * 64}
        with self.assertRaisesRegex(ValueError, "conflicting captures"):
            latest([conflict, original])
        self.assertEqual(latest([conflict, original], asof="2026-12-02T17:56Z"),
                         latest([original], asof="2026-12-02T17:56Z"))

    def test_recent_captures_do_not_refresh_an_old_publication(self):
        original = report()
        repeat = {**original, "captured_at": "2026-12-02T23:20Z"}
        result = latest([original, repeat], asof="2026-12-02T23:22Z")
        self.assertEqual(result["state"], "stale_report")
        self.assertIsNone(result["audit"])


class GameDayEligibilityTests(TestCase):
    def test_only_complete_card_with_consistent_report_affirms_eligibility(self):
        result = self.evaluate_card()
        self.assertEqual(result["state"], "verified_game_day")
        self.assertTrue(result["ready_for_snapshot"])
        self.assertEqual(result["starter_evidence"], "unknown")
        self.assertEqual(len(result["status_observations"]), 10)
        self.assertEqual([row for row in result["status_observations"] if row["status"] == "out"],
                         [{"team": AWAY[0], "player_id": f"nba:{AWAY[1] * 10}", "status": "out"}])
        self.assertIn("#sha256=", result["game_card"]["evidence_ref"])
        self.assertNotIn("published_at", result["game_card"])

    def test_empty_partial_or_conflicting_sources_do_not_enable_snapshot(self):
        cases = {
            "missing_game_day_lists": lambda away: away["players"].clear(),
            "incomplete_game_day_roster": lambda away: away["players"].pop(),
            "conflicting_game_day_status": lambda away: away["players"].append(away["inactives"].pop()),
        }
        for state, change in cases.items():
            with self.subTest(state=state):
                game = self.game_card()
                change(game["awayTeam"])
                self.assert_blocked(self.evaluate_card(game=game), state)
        self.assert_blocked(self.evaluate_card(reports=[]), "no_report_at_cutoff")
        self.assert_blocked(self.evaluate_card(reports=[report()]), "unresolved_report_status")
        self.assert_blocked(self.evaluate_card(reports=[{**report(), "rows": []}]), "unconfirmed_inactives")

    def test_future_card_and_late_report_do_not_cross_cutoff(self):
        self.assert_blocked(self.evaluate_card(observed_at="2026-12-02T18:01Z"), "game_card_after_cutoff")
        self.assert_blocked(self.evaluate_card(observed_at="2026-12-02T16:59Z", asof="2026-12-02T23:00Z"),
                            "stale_game_card")
        self.assert_blocked(self.evaluate_card(reports=[{**report(), "captured_at": "2026-12-02T18:01Z"}]),
                            "no_report_at_cutoff")

    def test_rejects_duplicate_ids_wrong_game_and_non_pregame_card(self):
        game = self.game_card()
        game["awayTeam"]["inactives"].append(game["awayTeam"]["players"][0])
        with self.assertRaisesRegex(ValueError, "duplicate NBA game-day player"):
            self.evaluate_card(game=game)
        for field, value in (("gameId", "0022600329"), ("gameStatus", 3), ("period", 1), ("period", False)):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "scheduled fixture"):
                self.evaluate_card(game={**self.game_card(), field: value})

    def assert_blocked(self, result, state):
        self.assertEqual(result["state"], state)
        self.assertFalse(result["ready_for_snapshot"])
        self.assertEqual(result["status_observations"], [])

    @staticmethod
    def game_card():
        game = {"gameId": GAME, "gameStatus": 1, "period": 0, "gameTimeUTC": TIP}
        for side, (code, tid, _) in (("awayTeam", AWAY), ("homeTeam", HOME)):
            game[side] = {"teamTricode": code, "teamId": tid, "inactives": [],
                          "players": [{"personId": tid * 10 + i} for i in range(5)]}
        game["awayTeam"]["inactives"].append(game["awayTeam"]["players"].pop(0))
        return game

    def evaluate_card(self, *, game=None, reports=None, observed_at="2026-12-02T17:50Z", asof=CUTOFF):
        if reports is None:
            captured = report()
            captured["rows"].pop()
            reports = [captured]
        first, second = listings()
        raw = html({"props": {"pageProps": {"game": game or self.game_card()}}})
        return audit_game_day_eligibility(first=first, second=second, reports=reports, raw=raw,
                                         observed_at=observed_at, asof=asof)
