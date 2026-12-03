"""Offline parser tests for the independent official NBA injury-report PDFs.

Synthetic test PDFs; no official document is stored in the repository.
"""
import io
import unittest
from unittest.mock import Mock, patch

import pandas as pd
from reportlab.pdfgen.canvas import Canvas

from simulation_official_nba_injuries import (
    latest_report_url, load_official_injury_report, parse_official_word_pages,
    selected_official_injury_rows,
)

PDF_URL = ("https://ak-static.cms.nba.com/referee/injury/"
           "Injury-Report_2026-11-23_03_00PM.pdf")
NOW = "2026-11-23T20:20:00Z"


def sample_pdf(*, compact_teams=False):
    """Minimal NBA-column-layout PDF from synthetic text only."""
    buf = io.BytesIO()
    pdf = Canvas(buf, pagesize=(1000, 800))
    def line(y, date="", matchup="", team="", player="", status=""):
        if compact_teams:
            team = "".join(team.split())
        for x, txt in ((27,date),(239,matchup),(314,team),(507,player),(695,status)):
            if txt:
                pdf.drawString(x,y,txt)
    line(725,"11/23/2026","POR@PHI","Portland Trail Blazers",
         "Krejci, Vit","Out")
    line(704,player="Morant, Ja",status="Out")
    line(683,team="Philadelphia 76ers",player="Brown, Jaylen",
         status="Probable")
    line(657,"11/23/2026","NYK@BOS","New York Knicks",
         "Risk, Jane","Questionable")
    line(640,team="Boston Celtics",player="Healthy, John",status="Available")
    pdf.showPage()
    pdf.save()
    return buf.getvalue()


class MockResponse:
    def __init__(self, *, text="", content=b""):
        self.text, self.content = text, content
    def raise_for_status(self):
        pass


class OfficialSourceTests(unittest.TestCase):
    def test_latest_document_timestamp_from_nba_html(self):
        html = '<a href="'+PDF_URL+'">Latest</a>'
        found = latest_report_url(html, now=NOW)
        self.assertIsNotNone(found)
        self.assertEqual(found[1], PDF_URL)
        self.assertEqual(found[0].isoformat(), "2026-11-23T20:00:00+00:00")
        self.assertIsNone(latest_report_url(html, now="2026-11-24T04:10:00Z"))

    def test_real_pdf_column_extraction_with_matchup_boundaries(self):
        import pdfplumber
        with pdfplumber.open(io.BytesIO(sample_pdf())) as doc:
            extracted = parse_official_word_pages(
                [(p.width, p.extract_words()) for p in doc.pages])
        self.assertEqual(len(extracted), 5, extracted)
        por = [r for r in extracted if r["team"] == "POR"]
        phi = [r for r in extracted if r["team"] == "PHI"]
        self.assertEqual({x["player"] for x in por},
                         {"Vit Krejci", "Ja Morant"})
        self.assertEqual(phi[0]["player"], "Jaylen Brown")
        self.assertEqual(phi[0]["status"], "Probable")
        self.assertEqual(
            [r["status"] for r in extracted if r["team"] == "BOS"],
            ["Available"])

    def test_compact_team_labels_return_the_same_rows(self):
        import pdfplumber

        def extract(compact):
            with pdfplumber.open(io.BytesIO(sample_pdf(compact_teams=compact))) as doc:
                return parse_official_word_pages([(p.width, p.extract_words()) for p in doc.pages])

        actual = extract(True)
        self.assertEqual(len(actual), 5)
        self.assertEqual(actual, extract(False))

    def test_report_separates_fused_generational_suffixes(self):
        words = [
            {"top": 10, "x0": x, "text": label}
            for x, label in ((27, "11/23/2026"), (239, "POR@PHI"),
                             (314, "PortlandTrailBlazers"))
        ]
        names = ("SampleJr., Alex", "Sample Sr., Alex", "ExampleSr., Lee", "OtherJunior, Jamie")
        for row, name in enumerate(names, 1):
            words.extend([{"top": 10 * row, "x0": 507, "text": name},
                          {"top": 10 * row, "x0": 695, "text": "Out"}])

        rows = parse_official_word_pages([(1000, words)])
        self.assertEqual([row["player"] for row in rows],
                         ["Alex Sample Jr.", "Alex Sample Sr.", "Lee Example Sr.", "Jamie OtherJunior"])

    def test_unknown_or_wrong_team_clears_context_and_day_change_clears_matchup(self):
        def line(top, *cells):
            return [{"top": top, "x0": x, "text": text} for x, text in cells]

        first = [*line(10, (27, "11/23/2026"), (239, "POR@PHI"), (314, "PortlandTrailBlazers"),
                       (507, "First, Player"), (695, "Out"))]
        second = [
            *line(10, (27, "GameDate"), (314, "Team")),
            *line(20, (507, "Continued, Player"), (695, "Probable")),
            *line(30, (314, "ChicagoBulls"), (507, "Wrong, Player"), (695, "Out")),
            *line(40, (507, "NoContext, Player"), (695, "Out")),
            *line(50, (314, "Philadelphia76ers"), (507, "Valid, Player"), (695, "Out")),
            *line(60, (314, "UnknownTeam"), (507, "Unknown, Player"), (695, "Out")),
            *line(70, (507, "WrongContinuation, Player"), (695, "Out")),
            *line(80, (27, "11/24/2026"), (314, "Philadelphia76ers"), (507, "NewDay, Player"), (695, "Out")),
        ]
        extracted = parse_official_word_pages([(1000, first), (1000, second)])
        self.assertEqual([(row["player"], row["team"]) for row in extracted],
                         [("Player First", "POR"), ("Player Continued", "POR"), ("Player Valid", "PHI")])

    def test_fixture_and_game_date_prevents_other_team_injuries(self):
        html = '<a href="'+PDF_URL+'">Report</a>'
        def get(url, **_kwargs):
            return (MockResponse(text=html) if "nba.com/players" in url
                    else MockResponse(content=sample_pdf()))
        rows, meta = selected_official_injury_rows(
            "POR", "PHI", "2026-11-24T00:00:00Z",
            now=NOW, get=get)
        self.assertTrue(meta["available"], meta)
        self.assertEqual(meta["source"], "NBA oficjalny raport")
        self.assertEqual(len(rows), 3)
        self.assertEqual(set(rows["team"]), {"POR","PHI"})
        self.assertIn("Vit Krejci", set(rows["player"]))
        other, meta2 = selected_official_injury_rows(
            "POR", "PHI", "2026-11-25T00:00:00Z",
            now=NOW, get=get)
        self.assertFalse(meta2["available"])
        self.assertTrue(other.empty)

    def test_no_current_pdf_yields_explicit_unknown_not_healthy(self):
        html = '<a href="'+PDF_URL+'">Old report</a>'
        rows, meta = selected_official_injury_rows(
            "POR", "PHI", "2026-11-24T00:00:00Z",
            now="2026-11-24T05:10:00Z",
            get=lambda *_a, **_kw: MockResponse(text=html))
        self.assertTrue(rows.empty)
        self.assertFalse(meta["available"])

    def test_simulation_matchups_share_pdf_until_manual_refresh(self):
        from bestbets_simulations_canvas import (
            _official_injury_report, _official_selected_injury_feed,
        )

        pdf = sample_pdf()
        html = '<a href="' + PDF_URL + '">Current report</a>'
        getter = Mock(side_effect=lambda url, **_: (
            MockResponse(content=pdf) if url == PDF_URL else MockResponse(text=html)
        ))
        _official_injury_report.clear()
        self.addCleanup(_official_injury_report.clear)
        with patch("simulation_official_nba_injuries.requests.get", getter), \
             patch.object(pd.Timestamp, "now", return_value=pd.Timestamp(NOW)):
            first, first_meta = _official_selected_injury_feed(
                "POR", "PHI", "2026-11-24T00:00:00Z")
            second, second_meta = _official_selected_injury_feed(
                "NYK", "BOS", "2026-11-24T00:30:00Z")
            self.assertEqual([call.args[0] for call in getter.call_args_list],
                             ["https://www.nba.com/players/injury-report", PDF_URL])
            self.assertEqual(set(first["team"]), {"POR", "PHI"})
            self.assertEqual(set(second["team"]), {"NYK", "BOS"})
            self.assertEqual(first_meta["timestamp"], second_meta["timestamp"])
            _official_injury_report.clear()
            _official_selected_injury_feed("NYK", "BOS", "2026-11-24T00:30:00Z")
            self.assertEqual(getter.call_count, 4)

    def test_cached_league_report_expires_by_publication_time(self):
        html = '<a href="' + PDF_URL + '">Current report</a>'
        snapshot = load_official_injury_report(
            now=NOW, get=lambda url, **_: (
                MockResponse(content=sample_pdf()) if url == PDF_URL else MockResponse(text=html)
            ))
        rows, meta = selected_official_injury_rows(
            "POR", "PHI", "2026-11-24T00:00:00Z",
            now="2026-11-23T21:30:01Z", report_fetch=lambda: snapshot)
        self.assertTrue(rows.empty)
        self.assertFalse(meta["available"])


if __name__ == "__main__":
    unittest.main()
