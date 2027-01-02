import unittest

from bestbets_centre_data import build_centre_snapshot
from sources import parse_espn_schedule
from tracker_automation import upcoming_events


class ScheduleTransitions(unittest.TestCase):
    def test_same_id_changes_state_without_creating_a_second_fixture(self):
        sides = [{"homeAway": side, "team": {"abbreviation": code}, "score": score}
                 for side, code, score in (("home", "BOS", "100"), ("away", "CLE", "99"))]
        event = {"id": "401999999", "date": "2027-01-02T00:30Z",
                 "competitions": [{"competitors": sides}]}
        now = "2027-01-01T22:00Z"
        for label, stage, expected in (("SCHEDULED", "pre", "scheduled"),
                                       ("IN_PROGRESS", "in", "live"), ("FINAL", "post", "final"),
                                       ("POSTPONED", "pre", "postponed"),
                                       ("CANCELLED", "post", "canceled")):
            with self.subTest(label=label):
                event["status"] = {"type": {"name": "STATUS_"+label, "state": stage}}
                frame = parse_espn_schedule({"events": [event]})
                snapshot = build_centre_snapshot(frame, now=now)
                self.assertEqual([g["state"] for g in snapshot["calendar_games"]], [expected])
                self.assertEqual(len(upcoming_events(frame, now)), int(expected == "scheduled"))
