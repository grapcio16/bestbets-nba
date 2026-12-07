"""Render the shipped Props UI with an offline fixture shaped like Core #242."""

import argparse
from functools import lru_cache
from datetime import date, timedelta
import mimetypes
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).parent
ORIGIN = "http://fixture.hoopzaro.invalid"
VIEWPORTS = ((1231, 691), (1703, 923), (360, 800), (390, 844), (430, 932),
             (768, 1024), (769, 1024), (844, 390))
MARKETS = {"PTS": 113.25, "REB": 43.5, "AST": 24.5, "FG3M": 12.5, "FG3A": 34.5, "PRA": 181.25, "MIN": None}
DAY = "2026-12-03"
GAME_ID = "990015888"


def fixture():
    fixture = {"game_id": GAME_ID, "simulation_game_id": GAME_ID, "provider": "ESPN",
               "start_utc": f"{DAY}T02:30:00+00:00", "opponent": "CHA", "venue": "home"}
    profiles = {key: {"unit": "opposing_team_per_game", "status": "observed", "season": v,
                      "last10": v, "n": 4, "known_team_finals": 19,
                      "last10_n": 4, "last10_known_finals": 10}
                for key, v in MARKETS.items() if v is not None}
    profiles["PTS"] = {**profiles["PTS"], "n": 19, "last10_n": 10, "rank": {
        "position": 7, "teams": 30, "games_per_team": 10, "band": "difficult",
        "direction": "fewest_allowed_first", "rules_version": 1}}
    profiles["MIN"] = {"status": "not_applicable", "season": None, "unit": None}
    h2h = {"status": "observed", "n": 4, "games": [
        {"start_utc": f"2026-11-{day}T03:30:00Z", "value": value}
        for day, value in ((21, 21), (23, 22), (25, 25), (28, 32))]}
    context = {"version": 1, "opponent": "CHA", "source": "SYNTHETIC ESPN QA",
               "markets": profiles, "h2h": {key: h2h for key in MARKETS}}
    history = [{"date": f"2026-11-{day}", "matchup": "BOS vs CHA", "venue": "HOME",
                "PTS": score, "REB": 5, "AST": 6, "FG3M": 2, "FG3A": 5, "MIN": 31.25, "PRA": score + 11}
               for day, score in ((23, 22), (25, 25), (28, 32))]
    return {"name": "Amari Long-Surname Montgomery", "team": "BOS", "opponent": "CHA", "games": history,
            "market": "PTS", "side": "OVER", "line": 25, "season": "2026-27",
            "next_fixture": fixture, "next_game": "03.12 03:30", "matchup_context": context}


@lru_cache(maxsize=64)
def frontend(path):
    file = ROOT / path
    if file.is_file():
        return file.read_bytes()
    # The managed local worktree can be sparse. Serve only tracked assets from HEAD.
    entry = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, cwd=ROOT)
    return entry.stdout if entry.returncode == 0 else None


def local_asset(route):
    request = urlsplit(route.request.url)
    path = request.path.lstrip("/")
    if request.netloc != "fixture.hoopzaro.invalid" or not path.startswith("bestbets_reference_frontend/") or ".." in path:
        return route.abort()
    payload = frontend(path)
    if payload is None:
        return route.fulfill(status=404)
    return route.fulfill(body=payload, content_type=mimetypes.guess_type(path)[0] or "application/octet-stream")


def verify(browser, size, output):
    width, height = size
    mobile = width <= 768 or (width <= 1200 and height <= 500)
    page = browser.new_page(viewport={"width": width, "height": height}, is_mobile=mobile, has_touch=mobile,
                            reduced_motion="reduce", timezone_id="Europe/Warsaw", locale="pl-PL")
    page.context.route("**/*", local_asset)
    page.add_init_script("window.qaEvents=[];addEventListener('message',e=>{if(e.data?.type==='streamlit:setComponentValue')qaEvents.push(e.data.value)});")
    page.clock.set_fixed_time("2026-12-01T19:00:00Z")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(ORIGIN + "/bestbets_reference_frontend/index.html", wait_until="load")
    props = page.locator('#hz-mobile-nav [data-page="props"]' if mobile else 'aside [data-page="props"]')
    props.tap() if mobile else props.click()
    player = fixture()
    earlier = {"id": "990015887", "day": DAY, "state": "scheduled", "away": "IND", "home": "BOS",
               "start": f"{DAY}T01:00:00Z"}
    selected = {**earlier, "id": GAME_ID, "away": "CHA", "start": player["next_fixture"]["start_utc"]}
    home = {"calendar_today": DAY, "calendar_requested_day": DAY, "calendar_loaded_days": [DAY],
            "calendar_games": [earlier, selected], "games": [], "source": "SYNTHETIC ESPN QA"}

    def push(role, value, epoch, language="pl"):
        page.evaluate("payload=>window.postMessage({type:'streamlit:render',args:{payload}},'*')", {
            "auth": {"role": role, "logged_in": role in ("premium", "free", "admin"), "session_epoch": epoch},
            "display_preferences": {"language": language, "timeZone": "Europe/Warsaw", "hourCycle": "h23"},
            "home": home, "player": value, "premium_simulation": {"entitled": role in ("premium", "admin")}})

    defense = page.locator("#hero-defense")
    grade = page.locator("#hero-grade")
    details = page.locator("#defense-details")
    action = page.locator("#hz-props-open-simulation")
    push("premium", player, 1)
    expect(grade).to_have_text("#7")
    expect(grade).to_have_attribute("title", "Trudna defensywa · PTS dopuszczane w L10. #1 oznacza najmniej oddanych punktów. 30 drużyn, 10 meczów na drużynę.")
    expect(defense).to_have_text("113,25")
    expect(details).to_contain_text("19/19")
    expect(details).to_contain_text("1/4 traf. · 1 zwrot")
    expect(page.locator("#defense-title")).to_have_attribute("title", "Następny mecz u siebie")
    chart = page.locator("#chart-svg")
    expect(chart.locator(".bb-plot-bar")).to_have_count(3)
    if mobile:
        expect(chart.locator(".bb-plot-date").first).to_have_attribute("font-size","12")
        expect(chart.locator(".bb-venue-label")).to_have_count(3)
        assert chart.bounding_box()["height"] >= 219
    name = page.locator("#player-name")
    expect(name).to_have_text(player["name"])
    if output:
        page.evaluate("""() => {
            const mark=document.createElement('span');
            mark.textContent='DANE TESTOWE';
            mark.style.cssText='position:fixed;right:8px;top:6px;z-index:99999;pointer-events:none;background:#101a2e;color:#e6f5ff;font:700 10px Arial;padding:4px';
            document.body.append(mark);
        }""")
        page.screenshot(path=output / f"{width}x{height}-pts.png", animations="disabled")

    for market in ("REB", "AST", "FG3M", "PRA"):
        page.locator(f'.tab-control [data-market="{market}"]').click()
        expect(defense).to_have_text(str(MARKETS[market]).replace(".", ","))
        expect(grade).to_have_attribute("data-rank", "unavailable")
        expect(details).to_contain_text("4/19")
    expect(page.locator("#hero-defense-unit")).to_have_text("PRA/mecz")
    assert page.evaluate("!qaEvents.some(e=>e.type==='search')")
    page.locator('[data-side="UNDER"]').click()
    expect(details).to_contain_text("2/4 traf. · 1 zwrot")
    if output:
        page.screenshot(path=output / f"{width}x{height}-pra.png", animations="disabled")

    # Historical markets must not route to a model which does not predict them.
    page.locator('.tab-control [data-market="FG3A"]').click()
    expect(defense).to_have_text("34,5")
    expect(chart.locator(".bb-plot-bar")).to_have_count(3)
    expect(action).to_be_hidden()
    page.locator('.tab-control [data-market="MIN"]').click()
    expect(defense).to_have_text("—")
    expect(details).to_contain_text("Defensywa nie dotyczy minut")
    expect(chart.locator(".bb-plot-bar")).to_have_count(3)
    expect(action).to_be_hidden()
    page.locator('.tab-control [data-market="PTS"]').click()
    # Check all seven evidence keys independently.
    for market in MARKETS:
        result = page.evaluate("([p,market])=>HoopzaroPropsMatchup.view(p,{market,side:'OVER',line:25,language:'en'})", [player, market])
        assert result["value"] == (str(MARKETS[market]) if MARKETS[market] is not None else "—")
        if market == "MIN":
            assert result["rows"][0]["text"] == "No defense metric for minutes"
            assert result["grade"] == "—"
    # CDN supports opposition facts, but cannot select an ESPN simulation ID.
    push("admin", {**player, "next_fixture": {**player["next_fixture"], "provider": "NBA CDN"}}, 2)
    expect(defense).to_have_text("113,25")
    expect(action).to_be_hidden()
    for epoch, role in enumerate(("free", "guest"), 3):
        push(role, player, epoch)
        expect(defense).to_have_text("—")
        expect(grade).to_have_attribute("data-rank", "unavailable")
        expect(details).not_to_contain_text("113,25")

    if mobile and width==360:
        extended_games = [
            {**player["games"][i%3], "date": (date(2026,10,1)+timedelta(days=i)).isoformat(),
             "venue": "HOME" if i%2 else "AWAY", "matchup": "BOS vs CHA" if i%2 else "BOS @ CHA"}
            for i in range(25)
        ]
        push("premium", {**player, "games": extended_games}, 5)
        page.locator('[data-period="Season"]').click()
        expect(chart.locator(".bb-plot-date")).to_have_count(25)
        expect(chart.locator(".bb-venue-label")).to_have_count(25)
        scroller=page.locator("#props-chart-scroll")
        assert scroller.evaluate("e=>e.scrollWidth>e.clientWidth+300")
        scroller.evaluate("e=>e.scrollLeft=0")
        chart.locator(".bb-plot-date").last.scroll_into_view_if_needed()
        assert scroller.evaluate("e=>e.scrollLeft>0")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        page.locator('[data-period="L10"]').click()
        expect(chart.locator(".bb-plot-date")).to_have_count(10)
        if output:
            chart.scroll_into_view_if_needed()
            page.screenshot(path=output / f"{width}x{height}-mobile-chart.png", animations="disabled")
    push("premium", {**player, "next_fixture": None}, 5)
    expect(details).to_contain_text("Rywal do potwierdzenia")
    expect(action).to_be_hidden()
    # Do not silently substitute the earlier IND game or a conflicting tipoff.
    push("premium", {**player, "next_fixture": {**player["next_fixture"], "start_utc": f"{DAY}T02:31:00Z"}}, 5)
    expect(action).to_be_visible()
    action.click()
    expect(page.locator("#hz-props-bridge-note")).to_contain_text("Brak potwierdzonego")
    expect(page.locator("#simulations-pane")).to_be_hidden()
    push("premium", player, 5, language="en")
    expect(defense).to_have_text("113.25")
    expect(details).to_contain_text("1/4 hit")
    expect(action).to_be_visible()
    action.click()
    expect(page.locator("#hzm-match-picker-label")).to_have_text("CHA – BOS")
    assert page.evaluate("!qaEvents.some(e=>e.type==='search')")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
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
        for size in VIEWPORTS:
            verify(browser, size, args.output)
            print(f"{args.browser} {size[0]}x{size[1]} ok", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
