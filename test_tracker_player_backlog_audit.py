"""Offline evidence fixtures: no network requests and no database."""
import copy
import sys
import types
import unittest
from unittest.mock import patch

from tracker_player_backlog_audit import classify_final_player_evidence, fetch_public_evidence

GAME = {"game_id":"401001234","home":"BOS","away":"NYK",
        "home_score":110,"away_score":100,"status_code":3,
        "start_utc":"2026-12-15T01:00:00Z"}


def player(pid, *, flag=None, stats=None):
    item={"athlete":{"id":str(pid),"displayName":"Fixture "+str(pid)}}
    if flag is not None:
        item["didNotPlay"]=flag
    if stats is not None:
        item["stats"]=stats
    return item


def block(team, athletes):
    return {"team":{"abbreviation":team},"statistics":[{
        "labels":["MIN","PTS","REB","AST"],"athletes":athletes}]}


def payload():
    return {"header":{"id":GAME["game_id"],"competitions":[{
        "id":GAME["game_id"],"status":{"type":{"completed":True,"state":"post"}},
        "competitors":[
            {"homeAway":"home","team":{"abbreviation":"BOS"},"score":"110"},
            {"homeAway":"away","team":{"abbreviation":"NY"},"score":"100"}
        ]}]},
        "boxscore":{"players":[
            block("BOS",[player("123",flag=True),
                         player("456",flag=False,stats=["30","20","5","4"]),
                         player("789"),player("876",flag=False,stats=["0","0","0","0"])]),
            block("NY",[player("333",flag=False,stats=["30","21","5","4"])])
        ]}}


class PlayerEvidenceTests(unittest.TestCase):
    def test_explicit_dnp_distinct_from_missing_zero_minutes_and_played(self):
        report=classify_final_player_evidence(payload(),GAME)
        self.assertEqual(report["status"],"verified")
        self.assertEqual(report["observed_teams"],["BOS","NYK"])
        self.assertEqual(report["explicit_dnp"],[("123","BOS")])
        self.assertEqual(report["played"],[("333","NYK"),("456","BOS")])
        self.assertEqual(report["listed_unverified"],[("789","BOS"),("876","BOS")])
        self.assertNotIn(("999","BOS"),report["explicit_dnp"])

    def test_conflicting_dnp_and_played_rejected(self):
        p=payload()
        p["boxscore"]["players"][0]["statistics"][0]["athletes"].append(
            player("123",flag=False,stats=["12","2","1","1"]))
        report=classify_final_player_evidence(p,GAME)
        self.assertNotIn(("123","BOS"),report["explicit_dnp"])
        self.assertNotIn(("123","BOS"),report["played"])
        self.assertIn(("123","BOS"),report["listed_unverified"])

    def test_positive_minutes_dnp_rejected(self):
        p=payload()
        p["boxscore"]["players"][0]["statistics"][0]["athletes"][0]["stats"]=["11","2","1","1"]
        report=classify_final_player_evidence(p,GAME)
        self.assertEqual(report["explicit_dnp"],[])
        self.assertIn(("123","BOS"),report["listed_unverified"])

    def test_conflicting_team_rejected(self):
        p=payload()
        p["boxscore"]["players"][1]["statistics"][0]["athletes"].append(player("123",flag=True))
        report=classify_final_player_evidence(p,GAME)
        self.assertEqual(report["explicit_dnp"],[])
        self.assertIn(("123","BOS"),report["listed_unverified"])
        self.assertIn(("123","NYK"),report["listed_unverified"])

    def test_conflicting_played_stats_are_not_verified(self):
        p=payload()
        p["boxscore"]["players"][0]["statistics"][0]["athletes"].append(
            player("456",flag=False,stats=["30","21","5","4"]))
        report=classify_final_player_evidence(p,GAME)
        self.assertNotIn(("456","BOS"),report["played"])
        self.assertIn(("456","BOS"),report["listed_unverified"])

    def test_partial_boxscore_never_implies_dnp(self):
        p=payload()
        p["boxscore"]["players"].pop()
        report=classify_final_player_evidence(p,GAME)
        self.assertEqual(report["status"],"partial")
        self.assertEqual(report["observed_teams"],["BOS"])
        self.assertEqual(report["explicit_dnp"],[("123","BOS")])
        self.assertNotIn(("333","NYK"),report["explicit_dnp"])

    def test_wrong_game_final_status_scores_and_tied_final_rejected(self):
        for kind in ("event","score","live","contradiction","tied"):
            p=payload()
            g=copy.deepcopy(GAME)
            if kind=="event":
                p["header"]["id"]="999"
            elif kind=="score":
                p["header"]["competitions"][0]["competitors"][0]["score"]="111"
            elif kind=="live":
                p["header"]["competitions"][0]["status"]["type"]={"state":"in"}
            elif kind=="contradiction":
                p["header"]["competitions"][0]["status"]["type"]={"name":"STATUS_FINAL",
                    "state":"post","completed":False}
            else:
                g["home_score"]=100
                p["header"]["competitions"][0]["competitors"][0]["score"]="100"
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                classify_final_player_evidence(p,g)

    def test_invalid_finite_or_fractional_actual_stats_not_verified(self):
        for stats in (["31","NaN","5","4"],["31","20.5","5","4"],["Infinity","20","5","4"]):
            p=payload()
            p["boxscore"]["players"][0]["statistics"][0]["athletes"][1]["stats"]=stats
            report=classify_final_player_evidence(p,GAME)
            self.assertNotIn(("456","BOS"),report["played"])

    def test_stale_source_never_classified(self):
        with patch.dict(sys.modules, {"sources":types.SimpleNamespace(memoized_json=lambda *a, **k: (payload(),{"stale":True,"timestamp":"now"}))}):
            result=fetch_public_evidence(GAME)
        self.assertEqual(result["status"],"unavailable")
        self.assertNotIn("explicit_dnp",result)


if __name__=="__main__":
    unittest.main()
