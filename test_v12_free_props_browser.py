"""Verify that navigation and editing never submit Free Props analysis."""
import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from test_v12_display_preferences_browser import DAY, GAME, ORIGIN, serve

LEADER = {
    "detail_key": "a" * 64, "athlete_id": "10", "name": "Testowy Lider",
    "market": "PTS", "value": 26, "team": "BOS", "opponent": "NYK", "date": DAY,
}
DETAIL = {"key": LEADER["detail_key"], "data": {
    "verified": True, "athlete_id": LEADER["athlete_id"], "date": DAY,
    "PTS": 26, "REB": 7, "AST": 5, "3PM": 3,
}}
SIZES = [(1672, 941), (360, 800), (390, 844), (430, 932), (768, 900), (769, 900), (844, 390)]


def verify(browser, size, output):
    width, height = size
    touch = width <= 768 or height <= 500
    page = browser.new_page(viewport={"width": width, "height": height},
                            has_touch=touch, is_mobile=touch, timezone_id="Asia/Tokyo")
    page.route("**/*", serve)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.clock.set_fixed_time("2026-12-01T21:45:00Z")
    page.goto(ORIGIN)
    frame = page.frame_locator("iframe")
    query = frame.locator("#query")
    heading = frame.locator("#props-heading")
    paywall = frame.locator("#hz-paywall-dialog")

    def push(role, epoch, enabled=False, details=None, error=""):
        page.evaluate("""packet => document.querySelector('iframe').contentWindow.postMessage(
            {type:'streamlit:render', args:{payload:packet}}, location.origin)""", {
            "auth": {"role": role, "logged_in": role != "guest", "session_epoch": epoch},
            "free_props_enabled": enabled,
            "display_preferences": {"language": "en", "timeZone": "Asia/Tokyo", "hourCycle": "h12"},
            "free_details": details, "error": error,
            "home": {"calendar_today": DAY, "calendar_loaded_days": [DAY], "calendar_games": [GAME],
                     "games": [GAME], "ticker": [GAME], "source": "Synthetic fixture",
                     "free_leader_day": DAY, "free_leaders": [LEADER]},
        })

    def nav(section):
        mobile = frame.locator(f'#hz-mobile-nav [data-page="{section}"]')
        (mobile if mobile.is_visible() else frame.locator(f'aside [data-page="{section}"]')).click()

    def search_requests():
        return page.evaluate("events.filter(event => event.type === 'search')")

    push("guest", 1, enabled=True)
    expect(frame.locator("#bestbets-centre")).to_be_visible()
    nav("props")
    query.fill("Testowy Lider over 14.5 points")
    query.press("Enter")
    expect(paywall).to_be_visible()
    assert not search_requests()
    page.keyboard.press("Escape")

    push("free", 2, enabled=True)
    expect(heading).to_contain_text("00:00 UTC")
    nav("home")
    frame.locator("[data-centre-free-key]").click()
    push("free", 2, enabled=True, details=DETAIL)
    referral = frame.locator("[data-centre-free-props]")
    expect(referral).to_be_visible()
    referral.click()
    expect(heading).to_be_visible()
    expect(query).to_have_value("Testowy Lider over 25.5 points")
    expect(query).to_be_focused()
    assert not search_requests()

    query.fill("Testowy Lider over 14.5 points")
    query.press("Enter")
    page.wait_for_function("events.some(event => event.type === 'search')")
    first, = search_requests()
    assert first["query"] == "Testowy Lider over 14.5 points" and first["session_epoch"] == 2
    push("free", 2, enabled=True, error="Dzienny limit Free wykorzystany. Kolejna analiza od 00:00 UTC.")
    expect(frame.locator("#notice")).to_contain_text("Dzienny limit Free wykorzystany.")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"free-props-{width}.jpg", quality=70)

    push("free", 3, enabled=False)
    expect(heading).to_contain_text("Analizy wymagają Premium")
    query.fill("Testowy Lider over 14.5 points")
    query.press("Enter")
    expect(paywall).to_be_visible()
    assert len(search_requests()) == 1
    page.keyboard.press("Escape")
    for index, role in enumerate(("premium", "admin"), start=2):
        push(role, index + 2)
        expect(heading).to_contain_text("Player prop analysis")
        query.fill("Testowy Lider over 14.5 points")
        query.press("Enter")
        page.wait_for_function("count => events.filter(e=>e.type==='search').length===count", arg=index)
        assert "session_epoch" not in search_requests()[-1]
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
