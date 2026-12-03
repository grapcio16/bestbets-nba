"""Render the shipped iframe against synthetic payloads, with no external requests."""
import argparse
import mimetypes
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).parent.resolve()
ORIGIN = "http://v12-preferences.test"
FRAME = "/bestbets_reference_frontend/index.html"
DAY = "2026-12-01"
GAME = {"id": "990876543", "away": "BOS", "home": "NYK", "start": "2026-11-30T23:30:00Z",
        "state": "scheduled", "day": DAY}
SIZES = [(1672, 941), (360, 800), (390, 844), (430, 932), (768, 900), (769, 900), (844, 390)]
HOST = f"""<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{{margin:0}}iframe{{border:0;width:100%;height:100dvh;display:block}}</style>
<iframe title="Hoopzaro" src="{FRAME}"></iframe><script>
window.events=[];
window.addEventListener("message", e => {{
  if(e.source===document.querySelector("iframe").contentWindow && e.data?.type==="streamlit:setComponentValue")
    window.events.push(e.data.value);
}});
</script>"""


def serve(route):
    parsed = urlsplit(route.request.url)
    path = (ROOT / parsed.path.lstrip("/")).resolve()
    if parsed.netloc != "v12-preferences.test":
        route.abort()
    elif parsed.path == "/":
        route.fulfill(content_type="text/html", body=HOST)
    elif path.is_relative_to(ROOT / "bestbets_reference_frontend") and path.is_file():
        route.fulfill(content_type=mimetypes.guess_type(path)[0] or "application/octet-stream", body=path.read_bytes())
    else:
        route.fulfill(status=404)


def verify(browser, size, output):
    width, height = size
    touch = width <= 768 or height <= 500
    page = browser.new_page(viewport={"width": width, "height": height}, has_touch=touch, is_mobile=touch,
                            locale="es-ES", timezone_id="Asia/Tokyo")
    page.route("**/*", serve)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.clock.set_fixed_time("2026-11-30T23:10:00Z")
    page.goto(ORIGIN)
    frame = page.frame_locator("iframe")
    dialog = frame.locator("#hza-dialog")
    language = dialog.locator("#hza-display-language")
    zone = dialog.locator("#hza-display-zone")
    clock = dialog.locator("#hza-display-clock")
    preview = dialog.locator("#hza-display-zone-preview")
    status = dialog.locator("#hza-display-status")

    def push(role, epoch, settings=None, storage=None, event_id=None, checkout_url="",
             game=GAME, details=None):
        page.evaluate("""packet=>document.querySelector('iframe').contentWindow.postMessage(
            {type:'streamlit:render',args:{payload:packet}}, location.origin)""", {
            "auth": {"role": role, "logged_in": role != "guest", "session_epoch": epoch},
            "display_preferences": settings,
            "premium_checkout_url": checkout_url,
            "display_preferences_storage": storage,
            "display_preferences_event": event_id,
            "schedule_game_details": details,
            "home": {"calendar_today": DAY, "calendar_loaded_days": [DAY], "calendar_games": [game],
                     "games": [game], "ticker": [game], "source": "Synthetic fixture"},
        })

    def open_preferences():
        mobile = frame.locator("#hz-mobile-more-trigger")
        if mobile.is_visible():
            mobile.click()
            frame.locator('#hz-mobile-more-panel [data-page="settings"]').click()
        else:
            frame.locator('aside [data-page="settings"]').click()
        frame.locator('.hza-tile[data-hza-open="preferences"]').click()
        expect(dialog).to_be_visible()

    def choose(language_code, timezone, hour_cycle):
        language.select_option(language_code)
        zone.select_option(timezone)
        clock.select_option(hour_cycle)
        dialog.locator("#hza-display-save").click()

    nav = frame.locator("#hz-mobile-nav" if touch else "aside")
    paywall = frame.locator("#hz-paywall-dialog")
    premium = frame.locator(".hz-mobile-premium" if touch else "#hz-premium")
    settings = {"language": "pl", "timeZone": "", "hourCycle": ""}
    test_checkout_url = "https://checkout.stripe.com/c/pay/cs_test_fixture_123"

    push("guest", 1)
    expect(nav.locator('[data-page="home"]')).to_have_text("Home")
    if touch:
        expect(nav).to_have_attribute("aria-label", "Mobile navigation")
        expect(nav.locator("small")).to_have_text(["Home", "Props", "Games", "Simulations", "More"])
        assert nav.locator("small").evaluate_all(
            "items=>items.every(item=>item.scrollWidth<=item.clientWidth+1)")
        nav.locator("#hz-mobile-more-trigger").click()
        more = frame.locator("#hz-mobile-more-panel")
        expect(more.locator('[data-page="players"]')).to_contain_text("Players")
        expect(more.locator('[data-page="teams"]')).to_contain_text("Teams")
        expect(more.locator('[data-page="settings"]')).to_contain_text("Settings")
        expect(more.locator('[data-page="admin"]')).to_be_hidden()
        page.keyboard.press("Escape")
        expect(more).to_be_hidden()
    premium.click()
    if touch:
        preview_dialog = frame.locator("#bc-dialog")
        expect(preview_dialog.locator("#bc-dialog-title")).to_have_text("HOOPZARO Premium — coming soon")
        expect(preview_dialog.locator(".bc-dialog-close")).to_have_accessible_name("Close")
        expect(preview_dialog.locator("#bc-dialog-body")).to_contain_text("payments haven’t launched")
        preview_dialog.get_by_role("button", name="Got it").click()
        expect(preview_dialog).to_be_hidden()
        nav.locator('[data-page="props"]').click()
        query = frame.locator("#query")
        query.fill("Fixture Player over 25.5 pts")
        query.press("Enter")
    expect(paywall).to_have_attribute("lang", "en")
    expect(paywall.locator("#hz-paywall-title")).to_have_text("Upgrade to Premium")
    expect(paywall.locator("#hz-paywall-close")).to_have_accessible_name("Close Premium dialog")
    expect(paywall.locator("#hz-paywall-settings")).to_have_text("Go to Settings ›")
    expect(paywall.locator("#hz-paywall-checkout")).to_be_hidden()
    assert paywall.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"paywall-en-{width}.jpg", quality=80, animations="disabled")

    # Updating account locale while the dialog is open also refreshes its
    # checkout message. The test URL is never activated.
    push("free", 2, settings, checkout_url=test_checkout_url)
    expect(nav.locator('[data-page="home"]')).to_have_text("Centrum")
    expect(paywall).to_have_attribute("lang", "pl")
    expect(paywall.locator("#hz-paywall-title")).to_have_text("Przejdź na Premium")
    expect(paywall.locator("#hz-paywall-checkout")).to_have_text("Przetestuj zakup Premium ↗")
    expect(paywall.locator("#hz-paywall-checkout")).to_have_attribute("href", test_checkout_url)
    expect(paywall.locator("#hz-paywall-payment-note")).to_contain_text("Tryb testowy Stripe")
    expect(paywall.locator("#hz-paywall-settings")).to_be_hidden()
    assert not page.evaluate("events.some(e=>e.type==='search')")
    assert paywall.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"paywall-pl-{width}.jpg", quality=80, animations="disabled")

    page.keyboard.press("Escape")
    push("guest", 1)
    expect(nav.locator('[data-page="home"]')).to_have_text("Home")
    expect(paywall).to_be_hidden()
    open_preferences()
    expect(preview).to_have_text("Asia/Tokyo")
    expect(dialog.locator("#hza-display-language-label")).to_have_text("Navigation and date language")
    assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+2")
    choose("en", "America/Los_Angeles", "h12")
    expect(status).to_have_text("Saved in this browser.")
    if output and width in (1672, 390):
        dialog.locator(".hza-dialog-body").evaluate("e=>e.scrollTop=0")
        page.screenshot(path=output / f"preferences-{width}.jpg", quality=80)
    page.keyboard.press("Escape")

    games = frame.locator('#hz-mobile-nav [data-page="games"]')
    (games if games.is_visible() else frame.locator('aside [data-page="games"]')).click()
    expect(frame.locator(".hzs-date.selected")).to_have_attribute("data-hzs-day", DAY)
    expect(frame.locator("#hzs-board .hzs-game").first).to_contain_text("Nov 30")
    score = frame.locator("#hzs-board .hzs-mini-score").first
    expect(score).to_contain_text("03:30")
    expect(score).to_contain_text("PM")
    assert score.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"rollover-{width}.jpg", quality=80)

    schedule = frame.locator("#schedule-pane")
    game_page = schedule.locator("#hzv-game-page")
    back = game_page.locator("#hzv-game-back")
    search = schedule.locator("#hzv-search")
    upcoming = schedule.locator('[data-hzs-filter="scheduled"]')
    card = schedule.locator(f'#hzs-board [data-hzs-game="{GAME["id"]}"]')
    expect(schedule).to_have_attribute("lang", "en")
    expect(schedule.locator("h1")).to_contain_text("Schedule")
    expect(search).to_have_accessible_name("Search NBA games")
    expect(search).to_have_attribute("placeholder", "Search teams or games…")
    expect(upcoming).to_have_text("Upcoming")
    live_filter = schedule.locator('[data-hzs-filter="live"]')
    expect(live_filter).to_have_text("Live")
    expect(live_filter.locator(".hzs-live-dot")).to_be_visible()
    upcoming.click()
    search.fill("BOS")
    expect(card).to_contain_text("UPCOMING")
    card.click()
    expect(back).to_have_accessible_name("Back to Schedule")
    expect(game_page.get_by_role("heading", name="The game has not started")).to_be_visible()
    expect(game_page).to_contain_text("will be available after the game")
    expect(game_page.locator(".hzv-quarter-table, .hzv-compare-stats")).to_have_count(0)
    page.wait_for_function("events.some(e=>e.type==='schedule_game_details')")
    request = page.evaluate("events.find(e=>e.type==='schedule_game_details')")
    assert (request["game_id"], request["date"]) == (GAME["id"], DAY)

    # Keep the game open while the same account changes language. Fixture scores and
    # comparison metrics must remain intact, and missing history must read neutrally.
    final = {**GAME, "state": "final", "away_score": 97, "home_score": 111}
    details = {"id": GAME["id"], "day": DAY, "data": {
        "away": GAME["away"], "home": GAME["home"],
        "quarters": [{"period": f"Q{n}", "away": a, "home": h}
                     for n, (a, h) in enumerate([(31, 23), (26, 33), (19, 31), (21, 24)], 1)],
        "team_stats": [{"label": "Celne z gry %", "away": "40.0%", "home": "51.0%"}],
        "history": {"h2h": [], "recent": {"BOS": [], "NYK": []}},
    }}
    english = {"language": "en", "timeZone": "America/Los_Angeles", "hourCycle": "h12"}
    polish = {"language": "pl", "timeZone": "Europe/Warsaw", "hourCycle": "h23"}
    for preferences, winner, metric, history, back_label in (
        (english, "WINNER", "Field goal %", "No verified previous meetings", "Back to Schedule"),
        (polish, "ZWYCIĘZCA", "Celne z gry %", "Brak potwierdzonych wcześniejszych spotkań", "Wróć do Terminarza"),
    ):
        code = preferences["language"]
        push("free", 2, preferences, game=final, details=details)
        expect(game_page).to_be_visible()
        expect(schedule).to_have_attribute("lang", code)
        expect(back).to_have_accessible_name(back_label)
        expect(game_page.locator(".hzv-winner-badge")).to_have_text(winner)
        expect(game_page.locator(".hzv-quarter-total.is-winner")).to_have_text("111")
        expect(game_page.locator('.hzv-compare-row[data-hzv-metric="Celne z gry %"]')).to_contain_text(metric)
        expect(game_page.locator("#hzv-history-results")).to_contain_text(history)
        expect(schedule.locator(".hzs-date.selected")).to_have_attribute("data-hzs-day", DAY)
        geometry = game_page.evaluate("""page => {
            const documentWidth = document.documentElement.scrollWidth;
            const clipped = [...page.querySelectorAll(".hzv-winner-badge, .hzv-gc-callout span, .hzv-compare-row span")]
                .filter(el => el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1)
                .map(el => el.textContent.trim());
            return {documentWidth, width: innerWidth, clipped};
        }""")
        assert not geometry["clipped"] and geometry["documentWidth"] <= geometry["width"] + 1, geometry
        if output and width in (1672, 390):
            page.screenshot(path=output / f"game-center-{code}-{width}.jpg", quality=80, animations="disabled")
    assert page.evaluate("events.filter(e=>e.type==='schedule_game_details').length===1")
    back.click()
    expect(game_page).to_be_hidden()
    expect(upcoming).to_have_attribute("aria-pressed", "true")
    expect(live_filter).to_have_text("Na żywo")
    expect(search).to_have_value("BOS")
    expect(card).to_have_count(0)
    schedule.locator('[data-hzs-filter="all"]').click()
    expect(card).to_contain_text("97 – 111")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"schedule-pl-{width}.jpg", quality=80, animations="disabled")

    page.reload()
    push("guest", 2)
    open_preferences()
    expect(zone).to_have_value("America/Los_Angeles")

    push("free", 3)
    expect(dialog).to_be_hidden()
    open_preferences()
    expect(zone).to_have_value("")
    choose("pl", "Europe/Warsaw", "h23")
    expect(status).to_have_text("Zapisywanie ustawień…")
    page.wait_for_function("events.some(e=>e.type==='display_preferences')")
    saved = page.evaluate("events.find(e=>e.type==='display_preferences')")
    assert saved["session_epoch"] == 3
    assert saved["settings"] == {"language": "pl", "timeZone": "Europe/Warsaw", "hourCycle": "h23"}
    push("free", 3, saved["settings"])
    expect(status).to_have_text("Obowiązują w bieżącej sesji konta.")
    push("free", 4, storage="accountStorage")
    expect(dialog).to_be_hidden()
    open_preferences()
    expect(zone).to_have_value("")
    choose("pl", "Europe/Warsaw", "h23")
    page.wait_for_function("events.filter(e=>e.type==='display_preferences').length===2")
    failed = page.evaluate("events.filter(e=>e.type==='display_preferences').at(-1)")
    push("free", 4, storage="saveFailed", event_id=failed["id"])
    expect(status).to_have_text("Nie udało się zapisać na koncie. Spróbuj ponownie.")
    expect(zone).to_have_value("Europe/Warsaw")
    dialog.locator("#hza-display-save").click()
    expect(status).to_have_text("Zapisywanie ustawień…")
    page.wait_for_function("events.filter(e=>e.type==='display_preferences').length===3")
    retry = page.evaluate("events.filter(e=>e.type==='display_preferences').at(-1)")
    assert retry["session_epoch"] == 4 and retry["settings"] == failed["settings"]
    push("free", 4, retry["settings"], "accountStorage", retry["id"])
    expect(status).to_have_text("Zapisano na koncie.")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"account-preferences-{width}.jpg", quality=80)
    page.reload()
    push("free", 5, retry["settings"], "accountStorage")
    open_preferences()
    expect(zone).to_have_value("Europe/Warsaw")
    expect(status).to_have_text("Zapisano na koncie.")
    push("free", 6)
    expect(dialog).to_be_hidden()
    open_preferences()
    expect(zone).to_have_value("")
    push("guest", 7)
    expect(dialog).to_be_hidden()
    open_preferences()
    expect(zone).to_have_value("America/Los_Angeles")
    assert page.evaluate("events.filter(e=>e.type==='display_preferences').length===0")
    assert not page.evaluate("events.some(e=>e.type==='search')")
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
