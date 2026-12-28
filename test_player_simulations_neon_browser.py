"""Screenshot-matched Player Simulations, real-history semantics, guest gate.

All player names/statistics here are synthetic and never displayed live.
"""
from pathlib import Path
from shutil import which

from playwright.sync_api import sync_playwright

PAGE = (Path(__file__).parent / "bestbets_reference_frontend" / "index.html").as_uri()
OUT = Path("test-results/hoopzaro-player-v4")
OUT.mkdir(parents=True, exist_ok=True)


def main():
    with sync_playwright() as p:
        executable = which("chromium") or which("google-chrome")
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"],
                                    **({"executable_path": executable} if executable else {}))
        for width, height in ((1672, 941), (390, 844)):
            page = browser.new_page(viewport={"width": width, "height": height},
                                    device_scale_factor=1)
            page.clock.set_fixed_time("2026-11-21T12:00:00Z")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(PAGE, wait_until="load")
            mobile = page.locator('#hz-mobile-nav [data-page="simulations"]')
            if mobile.is_visible():
                mobile.click()
            else:
                page.locator('.nav-btn[data-page="simulations"]').click()
            day, game_id = "2026-11-23", "401999600"
            history = [
                {"date": "2026-11-%02d" % (i + 3),
                 "pts": float(18+i), "reb": float(3+i%2),
                 "ast": float(5+i%3), "pra": float(26+i+i%2+i%3),
                 "min": float(29+i%4)}
                for i in range(15)
            ]
            phi_logo = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGN8ZhPFwMDAxMDAwMDAAAAShgGAryh2VAAAAABJRU5ErkJggg=="
            mil_logo = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGOU29nAwMDAxMDAwMDAAAAP3AFbBNdn1AAAAABJRU5ErkJggg=="
            payload = {
                "brand": "", "auth": {"role": "premium"},
                "home": {"calendar_today": day, "calendar_loaded_days": [day],
                         "team_logos": {"PHI": phi_logo, "MIL": mil_logo},
                         "calendar_games": [
                             {"id": game_id, "day": day, "away": "MIL",
                              "home": "PHI", "state": "scheduled",
                              "away_logo": "team-logo:MIL",
                              "home_logo": "team-logo:PHI",
                              "start": "2026-11-23T02:00:00Z"}]},
                "premium_simulation": {
                    "entitled": True,
                    "game": {
                        "date": day, "game_id": game_id, "model_id": "research_form_v74",
                        "away_points": 111.0, "home_points": 120.0,
                        "total_points": 231.0, "away_win_pct": 28.6,
                        "home_win_pct": 71.4, "distributions": {},
                        "n_sims": 5000,
                        "model_context": {
                            "score_sd_samples": [19, 20],
                            "score_sd_points": [11.6, 12.9],
                            "rest_days": [1, 0],
                            "team_comparison": {},
                        },
                    },
                    "players": {
                        "date": day, "game_id": game_id, "model_id": "research_form_v74",
                        "home": "PHI",
                        "injury_watch": {"fresh": True,
                                         "checked_at": "2026-11-21T11:30:00Z",
                                         "valid_until": "2026-11-21T13:00:00Z",
                                         "rows": []},
                        "players": [
                            {"name": "Test Guard Alpha", "team": "PHI",
                             "pts": 20, "reb": 2.4, "ast": 6.5,
                             "position": "PG", "espn_id": "123456789",
                             "history": history,
                             "season_team_mean": {"pts": 25.0, "reb": 3.47,
                                                  "ast": 5.93, "pra": 34.4},
                             "season_team_games": 15},
                            {"name": "Test Forward Beta", "team": "MIL",
                             "pts": 17, "reb": 7.5, "ast": 3.2,
                             "espn_id": "", "history": []},
                        ],
                    },
                },
            }
            def push():
                page.evaluate(
                    "d => window.postMessage({type:'streamlit:render',args:{payload:d}}, '*')",
                    payload)
            push()
            # Native date input lives behind the custom calendar and is hidden.
            page.locator("#hzm-day-input").evaluate(
                """(el, day) => {el.value=day;
                     el.dispatchEvent(new Event('change',{bubbles:true}));}""", day)
            page.locator("#hzm-lab-tab-players").click()
            assert page.locator("#hzm-detail-grid").is_hidden()
            panel = page.locator("#hzv3")
            assert panel.is_visible()
            assert page.locator(".hzm-hero").is_hidden()
            native_desktop = width >= 1280
            heading = panel.locator(".hz-lab-roster-title" if native_desktop else ".hzv4-eyebrow")
            assert heading.is_visible()
            assert heading.inner_text().strip()
            assert page.locator("#hzv3-model-context").inner_text() == "MODEL V7.4 · PROJEKCJA"
            assert "5000 symulacji" in page.locator("#hzv3 .hzv3-description").inner_text() or (
                "Monte Carlo" in page.locator("#hzv3 .hzv3-description").inner_text())
            assert page.locator("#hzv3 img[src^='https://']").count() == 0, (
                "Public preview must not hotlink unlicensed player portraits.")
            assert page.locator("#hzv3 .hzv3-headshot").count() == 0
            assert page.locator("#hzv3-hist-title button.hzm-help-trigger").count() == 1
            assert page.locator("#hzv3-trend-title button.hzm-help-trigger").count() == 1
            painted_board = panel.locator(".hzv3-inspector") if native_desktop else panel
            styles=painted_board.evaluate("""el=>({
               gradient:getComputedStyle(el).backgroundImage,
               shadow:getComputedStyle(el).boxShadow
            })""")
            assert "gradient" in styles["gradient"] and "rgba" in styles["shadow"],styles

            assert page.locator("#hzv3-roster").is_visible()
            assert page.locator("#hzv3-inspector").is_visible()
            assert page.locator("#hzv3-analytics").count() == 0  # semantic section uses a class
            assert page.locator("#hzv3 .hzv3-analytics").is_visible()
            assert page.locator("#hzv3-version").inner_text() == "V7.4"
            assert page.locator("#hzv3-roster .hzv3-player").count() == 2
            assert "Test Guard Alpha" in page.locator("#hzv3-inspector").inner_text()
            assert page.locator("#hzv3-hist svg").count() == 1
            # TeamLogo follows the selected player's verified game team.
            emblem = page.locator("#hzv3-inspector .hzv3-athlete-team .hz-team-logo")
            assert emblem.count() == 1
            assert emblem.get_attribute("data-team") == "PHI"
            assert emblem.locator(".hz-team-logo-mark").inner_text() == "PHI"
            assert emblem.locator("img").count() == 0
            assert page.locator("#hzv3-inspector .hzv3-headshot").count() == 0
            if native_desktop:
                avatar = page.locator("#hzv3-inspector .hzv3-athlete-photo")
                card = page.locator("#hzv3-inspector")
                original = card.bounding_box()
                for lang, title in (("en", "Historical distribution"), ("pl", "Rozkład historyczny")):
                    page.evaluate("lang => window.HoopzaroLocale.set(lang)", lang)
                    assert title in page.locator("#hzv3-hist-title").text_content()
                    circle = avatar.bounding_box()
                    initials = avatar.locator(".hzv3-avatar-fallback").bounding_box()
                    for axis, size in (("x", "width"), ("y", "height")):
                        offset = initials[axis] - circle[axis] + (initials[size] - circle[size]) / 2
                        assert abs(offset) < 0.5, (lang, axis, offset)
                assert card.bounding_box() == original
            color_style = page.evaluate("""() => {
                const inspector = document.querySelector("#hzv3-inspector");
                const card = document.querySelector(".hzv3-hist-card");
                return {
                    background: getComputedStyle(inspector).backgroundImage,
                    border: getComputedStyle(inspector).borderTopColor,
                    chart: getComputedStyle(card).backgroundImage,
                };
            }""")
            assert "radial-gradient" in color_style["background"], color_style
            assert "radial-gradient" in color_style["chart"], color_style
            assert page.locator("#hzv3-trend svg").count() == 1
            assert page.locator("#hzv3-hist svg rect").count() >= 24
            assert "L5 · liczba występów: 5" in page.locator("#hzv3-rates-note").inner_text()
            averages = page.locator("#hzv3-averages").inner_text()
            assert "Sezon" in averages, averages
            assert page.locator('#hzv3-averages [data-window="season"]').get_attribute("title") == "PHI · 15"
            assert "25,0" in averages, averages
            assert "—" not in averages, averages
            assert "Średnie minuty L5" in page.locator("#hzv3-inspector").inner_text()
            assert "30,6" in page.locator("#hzv3-inspector").inner_text()
            assert "Odchylenie SD" in page.locator("#hzv3-pace").inner_text()
            assert "12,3" in page.locator("#hzv3-pace").inner_text()
            assert page.locator("#hzv3-rates>div").count() == 2
            assert "OVER" in page.locator("#hzv3-rates").inner_text()
            assert "UNDER" in page.locator("#hzv3-rates").inner_text()
            assert page.locator("#hzv3-history-line").is_editable()
            # Both historical counts and history actions must stay in their cards.
            if width >= 1600:
                positions = page.evaluate("""() => {
                    const area=document.querySelector('.hzv3-rates-card').getBoundingClientRect();
                    const rows=[...document.querySelectorAll('#hzv3-rates>div')];
                    const card=document.querySelector('#hzv3-inspector').getBoundingClientRect();
                    const buttons=[...document.querySelectorAll('#hzv3-inspector [data-hzv3-props]')];
                    return {
                      lastRate:rows[rows.length-1].getBoundingClientRect().bottom,
                      rateBottom:area.bottom,
                      lastButton:buttons[buttons.length-1].getBoundingClientRect().bottom,
                      inspectorBottom:card.bottom,
                    }
                }""")
                assert positions["lastRate"] <= positions["rateBottom"]+1, positions
                assert positions["lastButton"] <= positions["inspectorBottom"]+1, positions
            assert "20,0" in page.locator('#hzv3-inspector [data-hzv3-metric="PTS"]').inner_text()
            assert page.locator("[data-hzv3-market]").count() == 4
            if width >= 1600:
                bounds = page.evaluate("""() => {
                    const rect = q => {
                        const r=document.querySelector(q).getBoundingClientRect();
                        return {x:r.x,y:r.y,width:r.width,height:r.height,right:r.right,bottom:r.bottom};
                    };
                    const row=document.querySelector('.hzv3-player');
                    const cells=[...row.querySelectorAll('.hzv3-player-stat')];
                    const values=cells.map(el=>{
                        const r=el.getBoundingClientRect();
                        return {left:r.left,right:r.right,width:r.width,scroll:el.scrollWidth,client:el.clientWidth};
                    });
                    return {
                        card:rect('#hzv3-inspector'),
                        roster:rect('.hzv3-roster-card'),
                        analytics:rect('.hzv3-analytics'),
                        summary:rect('.hzv3-summary'),
                        cells:values
                    };
                }""")
                assert bounds["card"]["width"]>225 and bounds["roster"]["width"]>210, bounds
                assert bounds["roster"]["right"]<bounds["card"]["x"]<bounds["analytics"]["x"], bounds
                assert abs(bounds["card"]["y"]-bounds["roster"]["y"]) < 2, bounds
                assert abs(bounds["analytics"]["y"]-bounds["roster"]["y"]) < 2, bounds
                assert bounds["summary"]["x"] >= bounds["roster"]["x"]-2, bounds
                assert bounds["summary"]["y"]>=bounds["card"]["bottom"]-1, bounds
                assert all(v["width"] >= 44 for v in bounds["cells"]), bounds
                assert all(v["scroll"] <= v["client"]+2 for v in bounds["cells"]), bounds
                assert all(l["right"] <= r["left"]+1 for l,r in zip(bounds["cells"],bounds["cells"][1:])),bounds
            page.locator('[data-hzv3-market="REB"]').click()
            assert page.locator("#hzv3-rates-title .hzv4-chart-title-text").inner_text() == "Historia O/U · REB"
            assert page.locator("#hzv3-hist-title button.hzm-help-trigger").count() == 1
            assert page.locator("#hzv3-trend-title button.hzm-help-trigger").count() == 1
            # Regression: earlier render replaced buttons with inert glyphs.
            page.locator("#hzv3-hist-title button.hzm-help-trigger").click()
            assert page.locator("#hzm-glossary-backdrop").is_visible()
            assert "historia i linia" in page.locator("#hzm-glossary-title").inner_text().lower()
            page.locator("#hzm-glossary-close").click()
            assert page.locator("#hzm-glossary-backdrop").is_hidden()
            page.locator("#hzv3-trend-title button.hzm-help-trigger").click()
            assert page.locator("#hzm-glossary-backdrop").is_visible()
            page.locator("#hzm-glossary-close").click()
            assert page.locator("#hzm-glossary-backdrop").is_hidden()
            assert page.locator("#simulations-pane img[src^='https://a.espncdn.com/']").count() == 0

            assert "2,4" in page.locator('#hzv3-inspector [data-hzv3-metric="REB"]').inner_text()
            assert page.locator('[data-hzv3-market="REB"]').get_attribute("aria-pressed") == "true"
            page.locator('[data-hzv3-window="10"]').click()
            assert page.locator('[data-hzv3-window="10"]').get_attribute("aria-pressed") == "true"
            assert page.locator("#hzv3-trend svg").count() == 1

            # Select a different athlete: logo must switch PHI -> MIL
            # without stale watermark or previous-team background.
            page.locator('#hzv3-roster [data-hzv3-pick="1"]').click()
            assert "Test Forward Beta" in page.locator("#hzv3-inspector").inner_text()
            assert emblem.get_attribute("data-team") == "MIL"
            assert emblem.locator(".hz-team-logo-mark").inner_text() == "MIL"
            page.locator('#hzv3-roster [data-hzv3-pick="0"]').click()
            assert emblem.get_attribute("data-team") == "PHI"
            if width < 500:
                native = page.evaluate("""()=>{
                  const shell=document.querySelector('#app-shell'),
                        stage=document.querySelector('#stage'),
                        board=document.querySelector('#hzv3'),
                        history=document.querySelector('#hzv3-hist'),
                        roster=document.querySelector('.hzv3-roster-card'),
                        right=document.querySelector('.hzv3-analytics'),
                        card=document.querySelector('#hzv3-inspector');
                  return {enabled:shell.classList.contains('hz-mobile-intelligence'),
                    transform:getComputedStyle(stage).transform,
                    stageWidth:stage.getBoundingClientRect().width,
                    panelWidth:board.getBoundingClientRect().width,
                    overflow:board.scrollWidth-board.clientWidth,
                    bodyHeight:document.body.scrollHeight,
                    viewHeight:window.innerHeight,
                    inspectorY:card.getBoundingClientRect().top,
                    rosterY:roster.getBoundingClientRect().top,
                    analyticsY:right.getBoundingClientRect().top,
                    font:parseFloat(getComputedStyle(board.querySelector('.hzv3-description')).fontSize)};
                }""")
                assert native["enabled"] and native["transform"]=="none",native
                assert 350<=native["stageWidth"]<=400,native
                assert native["panelWidth"]>=340,native
                assert native["overflow"]<=2,native
                assert native["font"]>=10,native
                assert native["inspectorY"]<native["rosterY"]<native["analyticsY"],native
                assert native["bodyHeight"]>native["viewHeight"]+500,native
                help_geometry=page.locator("#hzv3-hist-title").evaluate("""el=>{
                    const head=el.getBoundingClientRect(),
                          button=el.querySelector('button').getBoundingClientRect(),
                          card=el.closest('.hzv3-analytics-card').getBoundingClientRect();
                    return {iconTop:button.top,headerTop:head.top,
                           iconRight:button.right,cardRight:card.right}
                }""")
                assert help_geometry["iconTop"]<=help_geometry["headerTop"]+12,help_geometry
                assert help_geometry["iconRight"]<=help_geometry["cardRight"]-3,help_geometry
                page.locator("#hzv3-rates").scroll_into_view_if_needed()
                rates_visible=page.locator("#hzv3-rates").evaluate("""el=>{
                  const r=el.getBoundingClientRect();
                  return {top:r.top,bottom:r.bottom,height:window.innerHeight,
                    scroll:document.body.scrollTop};
                }""")
                assert rates_visible["top"]>=-2 and rates_visible["top"]<rates_visible["height"],rates_visible
                page.screenshot(path=str(OUT / "player-v4-mobile-rates-scrolled.png"))
                page.locator("#hzv3-averages").scroll_into_view_if_needed()
                page.screenshot(path=str(OUT / "player-v4-mobile-averages-scrolled.png"))
                page.evaluate("window.scrollTo(0,0);document.body.scrollTop=0")
                page.screenshot(path=str(OUT / "player-v4-mobile-first-fold.png"))
            else:
                page.evaluate("""() => {document.activeElement?.blur();
                  document.querySelector('#work').scrollTop=0;window.scrollTo(0,0);}""")
                page.screenshot(path=str(OUT / "player-v4-desktop-first-fold.png"))
            page.screenshot(path=str(OUT / f"player-simulations-neon-{width}x{height}.png"))
            payload["premium_simulation"] = {"entitled": False, "game": None, "players": None}
            payload["auth"] = {"role": "free"}
            push()
            assert page.locator("#hzv3-roster .hzv3-player").count() == 0
            assert "Test Guard Alpha" not in page.locator("#hzv3-inspector").inner_text()
            assert page.locator("#hzv3-hist svg").count() == 0
            assert "Premium" in page.locator("#hzv3-roster").inner_text()
            if width<500:
                page.locator("#hzm-lab-tab-results").click()
                assert page.locator("#app-shell").evaluate(
                  "el=>el.classList.contains('hz-mobile-intelligence')")
                page.locator('#hz-mobile-nav [data-page="home"]').click()
                assert not page.locator("#app-shell").evaluate(
                  "el=>el.classList.contains('hz-mobile-intelligence')")
            assert not errors, (width, height, errors)
            page.close()
        browser.close()
    print("Player Simulations neon parity, real L5, PTS/REB toggle, responsive and guest isolation OK")


if __name__ == "__main__":
    main()
