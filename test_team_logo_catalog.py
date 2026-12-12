import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

import team_logos as logos


class TeamLogoCatalogTests(unittest.TestCase):
    def test_default_catalog_has_thirty_stable_ids_and_neutral_graphics(self):
        with patch.dict(os.environ, {}, clear=True):
            catalog = logos.team_logo_catalog()
            self.assertEqual(len(catalog), 30)
            self.assertEqual(len({entry["id"] for entry in catalog.values()}), 30)
            self.assertEqual(catalog["BOS"], {"id": 1610612738, "image": ""})
            self.assertTrue(all(not entry["image"] for entry in catalog.values()))
            self.assertEqual(logos.logo_file("BOS"), logos.BADGES / "BOS.png")

    def test_switch_and_transparent_asset_preserve_original_dimensions(self):
        with TemporaryDirectory() as directory:
            asset = Path(directory) / "1610612738.png"
            opaque = Path(directory) / "1610612737.png"
            Image.new("RGB", (72, 36), "blue").save(opaque)
            Image.new("RGBA", (30, 30)).save(Path(directory) / "1610612751.png")
            badge = Image.new("RGBA", (90, 50))
            badge.putpixel((45, 25), (2, 100, 200, 255))
            badge.save(asset)
            with patch.object(logos, "OFFICIAL", Path(directory)):
                with patch.dict(os.environ, {"HOOPZARO_OFFICIAL_TEAM_LOGOS": "true"}):
                    catalog = logos.team_logo_catalog()
                    self.assertRegex(catalog["BOS"]["image"], r"^team_logos_licensed/1610612738\.png\?v=[0-9a-f]{12}$")
                    self.assertEqual(catalog["ATL"]["image"], "")
                    self.assertEqual(catalog["BKN"]["image"], "")
                    self.assertEqual(catalog["NYK"]["image"], "")
                    self.assertEqual(logos.logo_file("BOS"), asset)
                    with Image.open(logos.logo_file("BOS")) as image:
                        self.assertEqual(image.size, (90, 50))
                with patch.dict(os.environ, {"HOOPZARO_OFFICIAL_TEAM_LOGOS": "false"}):
                    self.assertEqual(logos.team_logo_catalog()["BOS"]["image"], "")
                    self.assertEqual(logos.logo_file("BOS"), logos.BADGES / "BOS.png")
