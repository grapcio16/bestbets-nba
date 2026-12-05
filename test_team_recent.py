"""Tests for the verified, shared public NBA team-history contract."""

from datetime import datetime, timezone
import unittest
from unittest.mock import patch

from bestbets_team_recent import load_team_recent_results


CUTOFF = datetime(2026, 12, 5, 5, tzinfo=timezone.utc)
SEASON = 2027


def game(key, start, *, scores=(109, 113), phase=2, year=SEASON, completed=True, state="post"):
    key = str(key)
    return {
        "id": key,
        "date": start,
        "season": {"type": phase, "year": year},
        "status": {"type": {"state": state, "completed": completed}},
        "competitions": [{
            "id": key,
            "competitors": [{
                "homeAway": side, "team": {"abbreviation": team}, "score": str(score),
            } for side, team, score in zip(("away", "home"), ("BOS", "DET"), scores)],
        }],
    }


class TeamsRecentResultsTest(unittest.TestCase):
    def test_regular_season_finals_are_sorted_deduplicated_and_capped(self):
        older = [game(100000 + day, f"2026-11-{day:02}T23:00Z") for day in range(18, 30)]
        boundary = game(200001, "2026-12-01T02:00Z")
        latest = game(200002, "2026-12-02T03:00Z", scores=(119, 111))
        duplicate = game(200003, "2026-12-03T03:00Z")
        conflicting = game(200003, "2026-12-03T03:00Z", scores=(115, 119))
        ignored = [
            game(200004, "2026-12-04T03:00Z", phase=3),
            game(200005, "2026-12-04T03:00Z", year=2026),
            game(200006, "2026-12-04T03:00Z", completed=False),
            game(200007, "2026-12-04T03:00Z", state="in"),
            game(200008, "2026-12-04T03:00Z", scores=(101, 101)),
            game(200009, "2026-12-12T03:00Z"),
            game(200010, "2026-12-04T03:00"),
        ]
        current = {"events": [latest, latest, duplicate, conflicting, boundary, *ignored]}
        previous = {"events": [boundary, *reversed(older)]}
        with patch("sources.memoized_json", side_effect=[(current, {}), (previous, {})]) as fetch:
            history = load_team_recent_results(now=CUTOFF, season_year=SEASON)
        self.assertEqual(history["coverage"], "partial")
        self.assertFalse(history["stale"])
        self.assertEqual([call.args[0] for call in fetch.call_args_list], [
            "espn-nba-scoreboard-month-202612", "espn-nba-scoreboard-month-202611",
        ])
        self.assertEqual(fetch.call_args_list[0].kwargs["params"], {"dates": "202612", "limit": 500})
        boston = history["teams"]["BOS"]
        self.assertEqual(len(boston), 10)
        self.assertEqual([item["id"] for item in boston[-2:]], ["200001", "200002"])
        self.assertEqual(boston[-1], {
            "id": "200002", "start_utc": "2026-12-02T03:00:00+00:00", "opponent": "DET",
            "points": 119, "allowed": 111, "won": True,
        })
        self.assertFalse(history["teams"]["DET"][-1]["won"])

    def test_provider_utah_alias_is_counted_in_both_team_samples(self):
        final = game(200012, "2026-12-02T03:00Z")
        final["competitions"][0]["competitors"][1]["team"]["abbreviation"] = "UTAH"
        with patch("sources.memoized_json", side_effect=[
            ({"events": [final]}, {}), ({"events": []}, {}),
        ]):
            history = load_team_recent_results(now=CUTOFF, season_year=SEASON)
        self.assertEqual(history["coverage"], "current")
        self.assertEqual(history["teams"]["BOS"][0]["opponent"], "UTA")
        self.assertTrue(history["teams"]["UTA"][0]["won"])

    def test_previous_month_error_keeps_verified_current_sample_and_stale_flag(self):
        payload = {"events": [game(200002, "2026-12-02T03:00Z")]}
        with patch("sources.memoized_json", side_effect=[(payload, {"stale": True}), RuntimeError()]):
            history = load_team_recent_results(now=CUTOFF, season_year=SEASON)
        self.assertEqual(history["coverage"], "partial")
        self.assertTrue(history["stale"])
        self.assertEqual(len(history["teams"]["DET"]), 1)

    def test_missing_or_truncated_current_month_never_presents_older_form(self):
        for payload in (None, {"events": [None] * 500}):
            with self.subTest(events=payload is not None):
                with patch("sources.memoized_json", return_value=(payload, {})) as fetch:
                    history = load_team_recent_results(now=CUTOFF, season_year=SEASON)
                fetch.assert_called_once()
                self.assertEqual(history["coverage"], "unavailable")
                self.assertEqual(history["teams"], {})


if __name__ == "__main__":
    unittest.main()
