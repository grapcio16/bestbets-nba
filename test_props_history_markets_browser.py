"""Run the real Props renderer with synthetic histories and local assets."""

import argparse
import mimetypes
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).parent.resolve()
ORIGIN = "http://fixture.hoopzaro.invalid"
FRONTEND = ROOT / "bestbets_reference_frontend"
SIZES = ((1671, 941), (1703, 923), (360, 800), (390, 844), (430, 932), (768, 900), (769, 900), (844, 390))
MARKETS = ("PTS", "REB", "AST", "FG3M", "FG3A", "PRA", "MIN")


def local_asset(route):
    url = urlsplit(route.request.url)
    asset = (ROOT / url.path.lstrip("/")).resolve()
    if url.netloc != "fixture.hoopzaro.invalid" or not asset.is_relative_to(FRONTEND):
        route.abort()
    elif not asset.is_file():
        route.fulfill(status=404)
    else:
        route.fulfill(body=asset.read_bytes(),
                      content_type=mimetypes.guess_type(asset)[0] or "application/octet-stream")


def fixture():
    games = [
        {"date": f"2026-11-{day:02}", "matchup": f"BOS {'vs.' if day != 2 else '@'} ATL",
         "venue": "A" if day == 2 else "H", "PTS": 24, "REB": 6, "AST": 5, "FG3M": 0,
         "FG3A": attempts, "PRA": 35, "MIN": minutes}
        for day, attempts, minutes in ((1, 0, 27.5), (2, None, 31.25), (3, 3, 33.5))
    ]
    return {"name": "Fixture Athlete", "team": "BOS", "games": games, "opponent": "ATL",
            "defense": 114.5, "season": "2026-27", "market": "PTS", "line": 3, "side": "OVER"}


def verify(browser, size, output):
    width, height = size
    touch = width <= 768 or height <= 500
    page = browser.new_page(viewport={"width": width, "height": height}, has_touch=touch,
                            is_mobile=touch, reduced_motion="reduce")
    page.route("**/*", local_asset)
    page.add_init_script("""window.searchEvents=[];
        addEventListener('message', e => {
          if (e.data?.type==='streamlit:setComponentValue' && e.data.value?.type==='search')
            searchEvents.push(e.data.value.query);
        });""")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(ORIGIN + "/bestbets_reference_frontend/index.html")
    props = page.locator('#hz-mobile-nav [data-page="props"]')
    (props if props.is_visible() else page.locator('aside [data-page="props"]')).click()

    def render(role, player, epoch):
        page.evaluate("payload=>window.postMessage({type:'streamlit:render',args:{payload}},'*')",
                      {"auth": {"role": role, "session_epoch": epoch,
                                "logged_in": role != "guest"}, "player": player})

    player = {**fixture(), "next_game": "04.12 01:00"}
    heading = page.locator("#chart-heading")
    bars = page.locator("#chart-svg .bb-plot-bar")
    defense = page.locator("#hero-defense")
    render("premium", player, 1)
    expect(page.locator("#player-name")).to_have_text(player["name"])
    expect(defense).to_have_text("114.5")
    market_buttons = page.locator(".tab-control [data-market]")
    assert market_buttons.evaluate_all("(buttons)=>buttons.map(button=>button.dataset.market)") == list(MARKETS)
    for market in MARKETS:
        page.locator(f'.tab-control [data-market="{market}"]').click()
        expect(page.locator("#market")).to_have_value(market)
    expect(heading).to_contain_text("Minutes")
    expect(defense).to_have_text("—")

    if width > 768 and not touch:
        expect(page.locator("#props-next-matchup")).to_have_text("vs ATL")
        expect(page.locator("#props-next-tip")).to_have_text("04.12 01:00")
        expect(page.locator(".props-insight")).to_be_visible()
        expect(page.locator("#props-insight-opponent")).to_have_text("vs ATL")
        expect(page.locator("#props-insight-opponent-note")).to_have_text("Defensywa nie dotyczy minut")
        expect(page.locator("#market-trigger")).to_be_hidden()
        page.locator('[data-market="FG3A"]').click()
        expect(page.locator("#chart-svg")).to_have_attribute("viewBox", "0 0 581 224")
        for control in (".tab-control", ".period-control", ".line-control", ".side-control"):
            assert page.locator(control).evaluate("el => el.scrollWidth <= el.clientWidth + 1"), control
    else:
        expect(page.locator(".props-next-game")).to_be_hidden()
        expect(page.locator(".props-insight")).to_be_hidden()
        expect(page.locator("#take-text")).to_be_visible()
        page.locator("#market-trigger").click()
        expect(page.locator("#market-options [role=option]")).to_have_count(7)
        page.locator('[data-market-choice="FG3A"]').click()
        expect(page.locator("#chart-svg")).to_have_attribute("viewBox", "0 0 581 185")
    expect(heading).to_contain_text("3-Point Attempts")
    expect(page.locator("#props-insight-opponent-note")).to_have_text("Brak potwierdzonej oceny rynku")
    rate_value = page.locator("#rate10")
    rate_card = rate_value.locator("..")
    expect(rate_value).to_have_text("0%")
    expect(rate_card).to_have_attribute("data-hit-rate", "")
    assert rate_card.evaluate("el => el.style.getPropertyValue('--props-hit-rate')") == "0%"
    expect(bars).to_have_count(2)
    expect(bars.nth(0)).to_have_attribute("fill", "#ff514b")
    expect(bars.nth(1)).to_have_attribute("fill", "#ffac41")
    expect(page.locator("#props-insight-form")).to_have_text("0/2 · OVER 3.0")
    expect(page.locator("#props-insight-trend")).to_have_text("Śr. 1.5 · n=2")
    expect(page.locator("#props-insight-trend-note")).to_have_text("-1.5 względem linii · L10")
    page.locator('[data-side="UNDER"]').click()
    expect(page.locator("#props-insight-form")).to_have_text("1/2 · UNDER 3.0")
    expect(rate_value).to_have_text("50%")
    expect(page.locator("#sample10")).to_have_text("(1/2)")
    assert rate_card.evaluate("el => el.style.getPropertyValue('--props-hit-rate')") == "50%"
    overlay = rate_card.evaluate("el => getComputedStyle(el, '::after').content")
    assert (overlay not in ("none", "normal")) == (width > 768 and not touch)
    expect(bars.nth(0)).to_have_attribute("fill", "#00ec79")
    expect(bars.nth(1)).to_have_attribute("fill", "#ffac41")
    page.locator('[data-venue="AWAY"]').click()
    expect(bars).to_have_count(0)
    expect(rate_value).to_have_text("—")
    expect(rate_card).not_to_have_attribute("data-hit-rate", "")
    assert rate_card.evaluate("el => getComputedStyle(el, '::after').content") in ("none", "normal")
    expect(page.locator("#props-insight-form")).to_have_text("—")
    expect(page.locator("#props-insight-form-note")).to_have_text("Brak próby L10")
    expect(page.locator("#props-insight-trend")).to_have_text("—")
    page.locator('[data-venue="ALL"]').click()
    if width > 768 and not touch:
        assert page.locator(".props-insight > div").evaluate_all("""panels => panels.every(panel =>
            panel.scrollWidth <= panel.clientWidth + 1 &&
            panel.getBoundingClientRect().bottom <= panel.closest('#take').getBoundingClientRect().bottom
        )""")
    if output:
        page.screenshot(path=output / f"{width}x{height}-3pa.png")

    render("admin", {**player, "market": "MIN", "side": "UNDER", "line": 31.25}, 2)
    expect(page.locator("#hero-line")).to_have_text("31.25")
    expect(bars).to_have_count(3)
    expect(bars.nth(1)).to_have_attribute("fill", "#ffac41")
    expect(page.locator("#defense-details")).to_contain_text("nie dotyczy")
    expect(page.locator("#props-insight-opponent-note")).to_have_text("Defensywa nie dotyczy minut")
    if output:
        page.screenshot(path=output / f"{width}x{height}-min.png")
    assert page.evaluate("searchEvents.length") == 0
    page.locator("#search-btn").click()
    page.wait_for_function("searchEvents.length===1")
    assert page.evaluate("searchEvents[0]") == "Fixture Athlete under 31.25 MIN"
    for epoch, role in enumerate(("free", "guest"), start=3):
        render(role, None, epoch)
        expect(page.locator("#player-name")).not_to_have_text(player["name"])
        page.locator("#query").fill("Fixture Athlete over 3 3PA")
        page.locator("#search-btn").click()
        assert page.evaluate("searchEvents.length") == 1
        page.keyboard.press("Escape")
    assert not errors, errors
    page.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = getattr(pw, args.browser).launch()
        for size in SIZES:
            verify(browser, size, args.output)
            print(f"{args.browser} {size[0]}x{size[1]} ok", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
