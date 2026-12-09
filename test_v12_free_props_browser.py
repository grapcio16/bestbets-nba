"""Verify Props localization, role gates and explicit search submission."""
import argparse
import re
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
PLAYER = {
    "name": LEADER["name"], "team": "BOS", "position": "G", "opponent": "NYK",
    "season": "2026-27", "market": "PTS", "line": 14.5, "side": "OVER",
    "next_game": "03.12 00:30", "next_fixture": {"start_utc": "2026-12-02T23:30:00+00:00"},
    "games": [
        {"date": "2026-11-27", "matchup": "BOS vs. NYK", "venue": "H", "PTS": 18, "REB": 6},
        {"date": "2026-11-29", "matchup": "BOS @ NYK", "venue": "A", "PTS": 14, "REB": 4},
    ],
}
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

    def push(role, epoch, enabled=False, details=None, error="", language="en", player=None,
             time_zone="Asia/Tokyo", hour_cycle="h12"):
        page.evaluate("""packet => document.querySelector('iframe').contentWindow.postMessage(
            {type:'streamlit:render', args:{payload:packet}}, location.origin)""", {
            "auth": {"role": role, "logged_in": role != "guest", "session_epoch": epoch},
            "free_props_enabled": enabled,
            "display_preferences": {"language": language, "timeZone": time_zone, "hourCycle": hour_cycle},
            "free_details": details, "error": error, "player": player,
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
    expect(frame.locator("#notice")).to_have_text("Daily Free limit reached. Your next analysis is available at 00:00 UTC.")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"free-props-{width}.jpg", quality=70)

    push("free", 3, enabled=False)
    expect(heading).to_contain_text("Analysis requires Premium")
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
    push("admin", 5, language="pl", player=PLAYER)
    expect(heading).to_contain_text("Analiza zawodników")
    expect(query).to_have_value("Testowy Lider over 14.5 points")
    expect(frame.locator("#chart-svg .bb-plot-bar")).to_have_count(2)
    expect(frame.locator("#rate10")).to_have_text("50%")
    expect(frame.locator("#hero-grade")).to_have_text("—")
    expect(frame.locator("#defense-details")).to_contain_text("Brak potwierdzonych danych rywala")
    home_games = frame.locator('[data-venue="HOME"]')
    (home_games.tap if touch else home_games.click)()
    expect(frame.locator("#chart-heading")).to_have_text("Ostatnie 10 meczów (dom) — Punkty")
    expect(frame.locator("#chart-svg .bb-venue-label")).to_have_text(["H"])
    expect(frame.locator("#rate10")).to_have_text("100%")

    expect(frame.locator("#market-group")).to_have_count(0)
    expect(frame.locator(".tab-control [data-market]")).to_have_count(7)
    market = frame.locator('.tab-control [data-market="PTS"]')
    rebounds = frame.locator('.tab-control [data-market="REB"]')
    expect(market).to_have_accessible_name("PTS — Punkty")
    expect(market).to_have_attribute("aria-pressed", "true")
    expect(rebounds).to_have_accessible_name("REB — Zbiórki")
    (rebounds.tap if touch else rebounds.click)()
    expect(rebounds).to_have_attribute("aria-pressed", "true")
    expect(market).to_have_attribute("aria-pressed", "false")
    expect(frame.locator("#chart-heading")).to_have_text("Ostatnie 10 meczów (dom) — Zbiórki")
    (market.tap if touch else market.click)()
    expect(market).to_have_attribute("aria-pressed", "true")

    if output and width in (1672, 390):
        heading.scroll_into_view_if_needed()
        page.screenshot(path=output / f"props-pl-{width}.jpg", quality=70, animations="disabled")

    query.fill("Robocze zapytanie")
    push("admin", 5, player=PLAYER)
    expect(heading).to_contain_text("Player prop analysis")
    expect(query).to_have_value("Robocze zapytanie")
    expect(query).to_be_focused()
    expect(market).to_have_accessible_name("PTS — Points")
    expect(frame.locator("#chart-heading")).to_have_text("Last 10 Games (Home) — Points")
    expect(frame.locator("#chart-svg .bb-venue-label")).to_have_text(["H"])
    expect(frame.locator("#rate10")).to_have_text("100%")
    expect(frame.locator("#defense-details")).to_contain_text("No verified opponent data")
    subline = frame.locator("#hero-sub")
    expect(subline).to_contain_text(re.compile(r"Dec 3.*08:30\s*AM"))
    venue_label = frame.locator("#chart-svg .bb-venue-label").first
    venue_label.evaluate("el => { window.propsOriginalVenueLabel = el; }")
    push("admin", 5, player=PLAYER, time_zone="America/Los_Angeles", hour_cycle="h23")
    expect(subline).to_contain_text(re.compile(r"Dec 2.*15:30"))
    assert venue_label.evaluate("el => el === window.propsOriginalVenueLabel")
    expect(query).to_have_value("Robocze zapytanie")
    expect(query).to_be_focused()
    if output and width in (1672, 390):
        heading.scroll_into_view_if_needed()
        page.screenshot(path=output / f"props-en-{width}.jpg", quality=70, animations="disabled")
        if touch:
            frame.locator("#side-stats").scroll_into_view_if_needed()
            page.screenshot(path=output / f"props-en-results-{width}.jpg", quality=70, animations="disabled")

    help_button = frame.locator("#props-help-trigger")
    help_button.click()
    expect(frame.get_by_role("dialog", name="How to search")).to_be_visible()
    expect(frame.locator("#props-help-panel [data-help-query]").first).to_have_attribute(
        "data-help-query", "Jayson Tatum over 25.5 points"
    )
    page.keyboard.press("Escape")
    expect(help_button).to_be_focused()
    assert frame.locator("html").evaluate("el => el.scrollWidth <= window.innerWidth + 1")
    assert len(search_requests()) == 3

    legacy_player = {key: value for key, value in PLAYER.items() if key != "next_fixture"}
    push("admin", 5, player=legacy_player)
    expect(subline).to_contain_text("03.12 00:30")
    push("admin", 5, player=PLAYER, error="Wiersz 1: Brak linii, np. 25,5.")
    expect(frame.locator("#notice")).to_have_text("Row 1: Enter a line, for example 25.5.")
    assert len(search_requests()) == 3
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
