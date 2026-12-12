"""Static regression checks for the first mobile HOOPZARO Centrum iteration.

Full browser QA is still required in a device/browser-capable environment.
"""
from pathlib import Path
import re
import unittest


FRONTEND = Path(__file__).resolve().parent / "bestbets_reference_frontend"
HTML = (FRONTEND / "index.html").read_text(encoding="utf-8")
CSS = (FRONTEND / "mobile.css").read_text(encoding="utf-8")
CENTRE_JS = (FRONTEND / "centrum.js").read_text(encoding="utf-8")
TEAM_LOGO_JS = (FRONTEND / "hoopzaro_team_logo.js").read_text(encoding="utf-8")


class MobileCentrumStaticTests(unittest.TestCase):
    def test_desktop_centre_uses_native_width_and_legacy_routes_keep_scaling(self):
        self.assertIn("#app-shell{width:1231px", HTML)
        self.assertIn("#stage{width:1231px;height:691px", HTML)
        self.assertIn('const desktopHome=!mobileLayout && state.page==="home";', HTML)
        self.assertIn("const scale=nativeDesktop?1:viewportWidth/1231;", HTML)
        self.assertIn('root.style.transform=nativeDesktop?"none":"scale("+scale+")";', HTML)
        self.assertIn("const nativeDesktop=desktopHome||", HTML)

    def test_mobile_fluid_mode_and_orientation(self):
        self.assertIn("viewportWidth<=767", HTML)
        self.assertIn("viewportWidth<=1200 && window.innerHeight<=500", HTML)
        self.assertIn('root.style.transform="none";', HTML)
        self.assertIn('shell.style.width="100%";', HTML)
        self.assertIn('shell.style.height="auto";', HTML)
        self.assertIn("#stage.bb-home-active #bestbets-centre", CSS)
        self.assertIn("flex-direction:column", CSS)
        self.assertRegex(CSS, r"@media\s*\(min-width:768px\).*max-height:500px")
        self.assertIn("orientation:landscape", CSS)

    def test_mobile_navigation_and_more_menu_use_existing_routes(self):
        self.assertIn('id="hz-mobile-nav"', HTML)
        for route in ("home", "props", "games", "simulations",
                      "players", "teams", "settings", "admin"):
            self.assertIn(f'data-page="{route}"', HTML)
        self.assertIn('id="hz-mobile-more-trigger"', HTML)
        self.assertIn('id="hz-mobile-more-panel"', HTML)
        self.assertIn('closeMobileMore()', HTML)
        self.assertIn("position:fixed", CSS)

    def test_original_icons_match_routes_across_desktop_and_mobile(self):
        icons = {
            "home": "centre", "props": "props", "games": "games",
            "simulations": "simulations", "players": "players", "teams": "teams",
        }
        for route, icon in icons.items():
            with self.subTest(route=route):
                self.assertEqual(HTML.count(f'id="hz-icon-{icon}"'), 1)
                sidebar = re.search(
                    rf'<button class="nav-btn[^\"]*" data-page="{route}">(.+?)</button>',
                    HTML,
                )
                self.assertIsNotNone(sidebar)
                self.assertIn(f'<use href="#hz-icon-{icon}"/>', sidebar.group(1))
        bottom = HTML.split('<div class="bc-bottom">', 1)[1].split('</div>', 1)[0]
        for route in ("home", "simulations", "games", "players", "teams"):
            self.assertRegex(
                bottom,
                rf'data-centre-nav="{route}"[^>]*>.*?<use href="#hz-icon-{icons[route]}"/>',
            )
        mobile = HTML.split('id="hz-mobile-nav"', 1)[1].split('</nav>', 1)[0]
        for route in ("home", "props", "games", "simulations"):
            self.assertRegex(
                mobile,
                rf'data-page="{route}"[^>]*>.*?<use href="#hz-icon-{icons[route]}"/>',
            )
        self.assertIn('class="hz-premium-gem"', HTML)

    def test_live_centre_data_and_day_actions_are_reused(self):
        self.assertIn('id="bc-games-list"', HTML)
        self.assertIn('id="bc-ticker-games"', HTML)
        self.assertIn('id="bc-injury-watch"', HTML)
        self.assertIn('id="hz-mobile-day-label"', HTML)
        self.assertIn('data-centre-day-dir="-1"', HTML)
        self.assertIn('data-centre-day-dir="1"', HTML)
        self.assertIn('mobileDateLabel.textContent', CENTRE_JS)
        self.assertIn("changeDay(Number(dayDirection))", CENTRE_JS)
        self.assertIn("window.BestBetsCentre.render", HTML)

    def test_stylesheet_loaded_after_desktop_styles(self):
        self.assertLess(HTML.index('href="teams.css"'),
                        HTML.index('href="mobile.css"'))
        self.assertRegex(CSS, r"@media\s*\(max-width:767px\)")
        self.assertIn("#bestbets-centre .bc-bottom{display:none!important}", CSS)

    def test_team_icons_have_offline_fallbacks(self):
        self.assertIn("HoopzaroTeamLogo.render", CENTRE_JS)
        self.assertIn('class="hz-team-logo-mark"', TEAM_LOGO_JS)
        self.assertIn('loading="lazy" decoding="async"', TEAM_LOGO_JS)
        self.assertIn("!unavailable.has(record.image)", TEAM_LOGO_JS)

    def test_mobile_team_record_has_full_two_line_grid(self):
        self.assertIn("grid-template-columns:32px 48px minmax(0,1fr) 34px", CSS)
        self.assertIn("grid-column:3;grid-row:1;font-size:13px;text-align:left", CSS)
        self.assertIn("grid-column:3;grid-row:2;font-size:11px;text-align:left", CSS)


if __name__ == "__main__":
    unittest.main()
