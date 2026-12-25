"""Protect the approved desktop payload while reducing iframe requests."""
import re
import tempfile
import unittest
from pathlib import Path

from desktop_assets import _assemble, component_path


class DesktopAssetsTests(unittest.TestCase):
    def test_exact_scripts_styles_and_order(self):
        src = Path(__file__).parent / "bestbets_reference_frontend"
        original = (src / "index.html").read_text(encoding="utf-8")
        path = Path(component_path(src))
        bundled = (path / "index.html").read_text(encoding="utf-8")
        self.assertNotEqual(path, src)
        self.assertEqual(component_path(src), str(path))
        for ext, tag, pattern in (
            ("css", "style", r'<link rel="stylesheet" href="([^"]+\.css)">'),
            ("js", "script", r'<script src="([^"]+\.js)"></script>'),
        ):
            files = re.findall(pattern, original)
            self.assertTrue(files)
            for name in files:
                body = (src / name).read_text(encoding="utf-8")
                marker = f"<{tag}>{body}</{tag}>"
                ref = (f'<script src="{name}"></script>' if ext == "js"
                       else f'<link rel="stylesheet" href="{name}">')
                self.assertIn(marker, bundled, name)
                bundled = bundled.replace(marker, ref, 1)
        self.assertEqual(bundled, original)
        for asset in src.glob("*.svg"):
            self.assertEqual((path / asset.name).read_bytes(), asset.read_bytes())

    def test_unsafe_inline_content_stays_external(self):
        with tempfile.TemporaryDirectory() as root:
            src = Path(root)
            out = src / "result"
            out.mkdir()
            (src / "index.html").write_text('<script src="a.js"></script>')
            (src / "a.js").write_text('const end = "</ScRiPt>";')
            _assemble(src, out)
            for name in ("index.html", "a.js"):
                self.assertEqual((out / name).read_bytes(), (src / name).read_bytes())
