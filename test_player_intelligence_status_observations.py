"""Combine prior public team observations and official report facts offline."""
from copy import deepcopy
from unittest import TestCase

from player_intelligence.report_identity import audit_status_observations
from test_player_intelligence_nba_roster_page import AWAY, HOME, CUTOFF, observe, team_page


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
