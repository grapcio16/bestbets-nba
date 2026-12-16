import unittest

from research.player_archive import extract
from test_v8_shadow_data import BASE, source


def fixture():
    doc = source()
    rows = []
    for i, (team, fg, triples, ft) in enumerate([
        ("OKC", "44-90", "13-25", "19-25"), ("IND", "46-91", "15-30", "18-23")
    ]):
        pts = BASE["away_score" if i == 0 else "home_score"]
        athletes = [{"athlete": {"id": str(i*10+j)}, "stats":
                     ["48", str(pts), fg, triples, ft, "4", "3", "7"] if j == 1
                     else ["48", "0", "0-0", "0-0", "0-0", "0", "0", "0"]}
                    for j in range(1, 6)]
        athletes.append({"athlete": {"id": str(i*10+6)}, "didNotPlay": True})
        rows.append({"team": {"abbreviation": team}, "statistics": [{
            "labels": ["MIN","PTS","FG","3PT","FT","REB","AST","TO"],
            "athletes": athletes}]})
    doc["boxscore"]["players"] = rows
    return doc


class PlayerArchiveTests(unittest.TestCase):
    def test_boxscore(self):
        rows = extract(fixture(), BASE)["players"]
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[1]["fga"], 90)
        self.assertEqual(rows[1]["fg3a"], 25)
        self.assertEqual(rows[1]["fta"], 25)
        self.assertEqual(rows[1]["tov"], 7)
        self.assertNotIn("pts", rows[0])
        self.assertEqual(rows[0]["status"], "DNP")

    def test_bad_values_and_incomplete_totals(self):
        for index, value in [(0,"49"), (1,"119"), (2,"44-89"), (3,"13-12"),
                             (4,"19-24"), (5,""), (7,"-")]:
            with self.subTest(index=index):
                doc = fixture()
                doc["boxscore"]["players"][0]["statistics"][0]["athletes"][0]["stats"][index] = value
                with self.assertRaises(ValueError):
                    extract(doc, BASE)

    def test_bad_rosters(self):
        for issue in ["duplicate","missing","conflict","not_final","wrong_team"]:
            with self.subTest(issue=issue):
                doc = fixture()
                teams = doc["boxscore"]["players"]
                athletes = teams[0]["statistics"][0]["athletes"]
                if issue == "duplicate":
                    athletes[1]["athlete"]["id"] = "1"
                elif issue == "missing":
                    teams.pop()
                elif issue == "conflict":
                    athletes[0]["didNotPlay"] = True
                elif issue == "wrong_team":
                    teams[0]["team"]["abbreviation"] = "BOS"
                else:
                    doc["header"]["competitions"][0]["status"]["type"]["completed"] = False
                with self.assertRaises(ValueError):
                    extract(doc, BASE)

    def test_missing_minutes_are_not_a_dnp_or_zero(self):
        doc = fixture()
        group = doc["boxscore"]["players"][0]["statistics"][0]
        group["labels"].extend(["STL","BLK","PF","OREB","DREB","+/-"])
        for athlete in group["athletes"][:-1]:
            athlete["stats"].extend(["0"]*6)
        stats = ["--","0","0-0","0-0","0-0","0","0","0"]+["0"]*6
        group["athletes"].append({"athlete":{"id":"99"},"stats":stats})
        row = next(r for r in extract(doc,BASE)["players"] if r["player_id"]=="99")
        self.assertEqual(row["status"],"unresolved")
        self.assertIsNone(row["minutes"])
        self.assertNotIn("pts",row)
        stats[6] = "1"
        with self.assertRaises(ValueError):
            extract(doc,BASE)
