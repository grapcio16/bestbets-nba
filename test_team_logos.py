import unittest
from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import team_logos


class TeamLogoRightsTests(unittest.TestCase):
    def test_release_uses_bundled_badges_with_a_warm_official_cache(self):
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            cached_mark = cache / "BOS.png"
            cached_mark.write_bytes((team_logos.BADGES / "ATL.png").read_bytes())

            with patch.object(team_logos, "OFFICIAL", cache):
                for code in team_logos.TEAM_CODES:
                    with self.subTest(team=code):
                        badge = (team_logos.BADGES / f"{code}.png").read_bytes()
                        expected = "data:image/png;base64," + b64encode(badge).decode("ascii")
                        self.assertEqual(team_logos.logo_data_uri(code), expected)
                self.assertEqual(team_logos.logo_file("unknown"), team_logos.BADGES / "NBA.png")
                self.assertTrue(cached_mark.is_file())

    def test_release_skips_downloads_with_an_empty_official_cache(self):
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            http_get = Mock()
            with patch.object(team_logos, "OFFICIAL", cache), patch.object(team_logos.threading, "Thread") as worker:
                self.assertFalse(team_logos.refresh_logos_in_background(["BOS"]))
                self.assertFalse(team_logos.fetch_one_logo("BOS", http_get=http_get))
            worker.assert_not_called()
            http_get.assert_not_called()
            self.assertEqual(list(cache.iterdir()), [])
