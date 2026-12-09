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


def verify_centre(page, frame, nav, push, size, output):
    width, _ = size
    centre = frame.locator("#bestbets-centre")
    heading = centre.locator(".bc-hero-title h1")
    window = centre.locator("#bc-dialog")
    dismiss = window.locator(".bc-dialog-close")
    live = {**GAME, "state": "live", "away_score": 55, "home_score": 50, "status": "Q3 09:20"}
    leader = {"detail_key": "a" * 64, "athlete_id": "99010", "name": "Fixture Athlete",
              "date": DAY, "market": "PTS", "value": 26, "team": "BOS", "opponent": "NYK"}
    row = {"team": "BOS", "name": "Fixture Boston", "record_verified": True, "wins": 10, "losses": 4}
    home = {"calendar_today": DAY, "calendar_loaded_days": [DAY], "calendar_games": [live],
            "games": [live], "ticker": [live], "source": "Synthetic fixture",
            "coverage": f"Zweryfikowane dni {DAY}–{DAY}", "fetched_at": GAME["start"],
            "free_leader_day": DAY, "free_leaders": [leader], "form": [row], "form_options": [row],
            "injury_watch": {"available": True, "stale": True, "rows": [], "as_of": GAME["start"]}}
    en = {"language": "en", "timeZone": "America/Los_Angeles", "hourCycle": "h12"}
    pl = {"language": "pl", "timeZone": "Europe/Warsaw", "hourCycle": "h23"}

    push("free", 1, en, home=home)
    expect(centre).to_have_accessible_name("NBA Home")
    expect(heading).to_have_text("Home NBA")
    expect(centre.locator(".bc-panel-title").first).to_contain_text("Games of the day")
    expect(centre.locator(".bc-calendar-arrow").first).to_have_attribute("title", "Previous day")
    expect(centre.locator(".bc-pick-list")).to_contain_text("Scoring leader")
    expect(centre.locator("#bc-data-meta")).to_contain_text(f"Verified dates {DAY}–{DAY}")
    expect(centre.locator("#bc-injury-watch")).to_contain_text("has no entries")
    ticker = centre.locator(".bc-ticker-card")
    expect(ticker).to_contain_text("55–50")
    expect(ticker).to_contain_text("Q3 · 09:20")
    assert centre.evaluate("e=>document.documentElement.scrollWidth <= innerWidth+1")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"centrum-en-{width}.jpg", quality=80, animations="disabled")

    if width in (1672, 390, 844):
        # A duplicate snapshot keeps the same card and keyboard focus.
        ticker.focus()
        ticker.evaluate("el => { window.focusedTicker = el; }")
        push("free", 1, en, home=home)
        ticker.evaluate("async () => { await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))); }")
        assert ticker.evaluate("el => el === window.focusedTicker && el === document.activeElement")

        ticker.click()
        expect(window.locator("#bc-dialog-title")).to_have_text("NBA game")
        expect(window.locator("#bc-dialog-body")).to_contain_text("Score: BOS 55 – NYK 50")
        push("free", 1, pl, home=home)
        expect(window).to_have_attribute("lang", "pl")
        expect(window.locator("#bc-dialog-title")).to_have_text("Mecz NBA")
        expect(window.locator("#bc-dialog-body")).to_contain_text("Wynik: BOS 55 – NYK 50")
        expect(window.locator("#bc-dialog-body")).to_contain_text(DAY)
        expect(dismiss).to_have_accessible_name("Zamknij")
        dismiss.click()

        centre.locator("[data-centre-injury-report]").click()
        expect(window.locator("#bc-dialog-body")).to_contain_text("Źródło jest opóźnione")
        push("free", 1, en, home=home)
        expect(window.get_by_role("link", name="Official NBA injury report ↗")).to_be_visible()
        expect(window.locator("#bc-dialog-body")).to_contain_text("The source is delayed")
        dismiss.click()

        centre.locator("#bc-free-info-toggle").click()
        glossary = frame.locator("#bc-free-info-popup")
        expect(glossary).to_contain_text("What do the stats mean?")
        glossary.get_by_role("button", name="Close glossary").click()
        expect(glossary).to_be_hidden()

        centre.locator("[data-centre-free-key]").click()
        expect(window.locator("#bc-dialog-body")).to_contain_text("Loading game stats from ESPN")
        push("free", 1, en, home=home, free_details={"key": leader["detail_key"], "data": {
            "verified": True, "athlete_id": leader["athlete_id"], "date": DAY,
            "PTS": 26, "REB": 7, "AST": 5, "3PM": 3}})
        values = window.locator(".bc-free-stat strong")
        expect(values).to_have_text(["26", "7", "5", "3"])
        expect(window.locator("#bc-dialog-body")).to_contain_text("historical stats")
        push("free", 1, pl, home=home)
        expect(window.locator("#bc-dialog-title")).to_have_text("Fixture Athlete — występ NBA")
        expect(values).to_have_text(["26", "7", "5", "3"])
        expect(window.locator("#bc-dialog-body")).to_contain_text("Potwierdzony wynik")
        bounds = window.locator(".bc-dialog").bounding_box()
        assert bounds and bounds["x"] >= -1 and bounds["x"] + bounds["width"] <= width + 1, bounds
        assert bounds["y"] >= -1 and bounds["y"] + bounds["height"] <= size[1] + 1, bounds
        if width == 390 or size[1] <= 500:
            nav_bounds = nav.bounding_box()
            assert nav_bounds and bounds["y"] + bounds["height"] <= nav_bounds["y"] + 1, (bounds, nav_bounds)
        if output and width in (1672, 390, 844):
            page.screenshot(path=output / f"centrum-pl-details-{width}.jpg", quality=80, animations="disabled")
        if width == 1672:
            window.locator("[data-centre-free-props]").click()
            expect(frame.locator("#query")).to_have_value("Fixture Athlete over 25.5 points")
            assert not page.evaluate("events.some(event => event.type === 'search')")
            nav.locator('[data-page="home"]').click()
        elif width == 844:
            body = window.locator("#bc-dialog-body")
            assert body.evaluate("el => el.scrollHeight > el.clientHeight")
            body.evaluate("el => { el.scrollTop = el.scrollHeight; }")
            assert body.evaluate("el => el.scrollTop > 0")
            if output:
                page.screenshot(path=output / "centrum-pl-details-844-scrolled.jpg", quality=80, animations="disabled")
            window.get_by_role("button", name="Rozumiem").click()
        else:
            dismiss.click()
        if output and width in (1672, 390):
            nav.locator('[data-page="home"]').click()
            page.screenshot(path=output / f"centrum-pl-{width}.jpg", quality=80, animations="disabled")

        catalogue = {"players": [{"id": leader["athlete_id"], "name": leader["name"],
                                  "team": leader["team"], "position": "PG"}],
                     "coverage": {"teams_loaded": 1, "fetched_at": GAME["start"]}}
        centre.locator("#bc-players-toggle").click()
        picker = centre.locator("#bc-players-picker")
        search = picker.locator("#bc-players-search")
        expect(picker).to_contain_text("Pobieranie pełnej listy NBA")
        search.fill("Fixture")
        push("free", 1, en, home=home, player_catalog=catalogue)
        expect(picker).to_contain_text("Current NBA rosters")
        expect(search).to_have_accessible_name("Find a player")
        expect(search).to_have_value("Fixture")
        expect(search).to_be_focused()
        result = picker.locator(".bc-catalog-athlete")
        expect(result).to_contain_text(leader["name"])
        result.get_by_role("button").click()
        expect(centre.locator(".bc-watch-row")).to_contain_text(leader["name"])
        page.keyboard.press("Escape")
        expect(picker).to_be_hidden()

    push("guest", 1)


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
             game=GAME, details=None, home=None, free_details=None, player_catalog=None,
             offer_override=None):
        page.evaluate("""packet=>document.querySelector('iframe').contentWindow.postMessage(
            {type:'streamlit:render',args:{payload:packet}}, location.origin)""", {
            "auth": {"role": role, "logged_in": role != "guest", "session_epoch": epoch},
            "display_preferences": settings,
            "premium_checkout_url": checkout_url,
            "premium_offer": offer_override if offer_override is not None else {
                "status": "preview", "checkout_enabled": False, "currency": "usd", "plans": [
                    {"key": "weekly", "amount_minor": 599, "recurring": False, "duration_hours": 168},
                    {"key": "monthly", "amount_minor": 1499, "recurring": True, "duration_hours": None},
                ]},
            "display_preferences_storage": storage,
            "display_preferences_event": event_id,
            "schedule_game_details": details,
            "free_details": free_details,
            "player_catalog": player_catalog,
            "home": home if home is not None else {"calendar_today": DAY, "calendar_loaded_days": [DAY], "calendar_games": [game],
                     "games": [game], "ticker": [game], "source": "Synthetic fixture"},
        })

    def open_preferences():
        mobile = frame.locator("#hz-mobile-more-trigger")
        if mobile.is_visible():
            mobile.click()
            frame.locator('#hz-mobile-more-panel [data-page="settings"]').click()
        else:
            frame.locator('#stage > aside [data-page="settings"]').click()
        frame.locator('.hza-tile[data-hza-open="preferences"]').click()
        expect(dialog).to_be_visible()

    def choose(language_code, timezone, hour_cycle):
        language.select_option(language_code)
        zone.select_option(timezone)
        clock.select_option(hour_cycle)
        dialog.locator("#hza-display-save").click()

    nav = frame.locator("#hz-mobile-nav" if touch else "#stage > aside")
    paywall = frame.locator("#hz-paywall-dialog")
    premium = frame.locator(".hz-mobile-premium" if touch else "#hz-premium")
    settings = {"language": "pl", "timeZone": "", "hourCycle": ""}
    test_checkout_url = "https://checkout.stripe.com/c/pay/cs_test_fixture_123"

    verify_centre(page, frame, nav, push, size, output)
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
    expect(paywall).to_have_attribute("lang", "en")
    expect(nav).to_be_visible()
    expect(frame.locator("#bestbets-centre")).to_be_hidden()
    expect(paywall.locator("#hz-paywall-title")).to_have_text("Upgrade to Premium")
    expect(paywall.locator("#hz-paywall-close")).to_have_accessible_name("Back from Premium offer")
    expect(paywall.locator("[data-offer-plan]")).to_have_count(2)
    expect(paywall.locator("#hz-offer-weekly-price")).to_contain_text("5.99")
    expect(paywall.locator("#hz-offer-monthly-price")).to_contain_text("14.99")
    expect(paywall.locator("[data-offer-plan=weekly] button")).to_be_disabled()
    expect(paywall.locator("[data-offer-plan=monthly] button")).to_be_disabled()
    expect(paywall.locator("a[href]")).to_have_count(0)
    assert paywall.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"paywall-en-{width}.jpg", quality=80, animations="disabled")

    # Updating account locale refreshes the same offer. An injected old
    # Stripe URL must not create an active checkout link.
    push("free", 2, settings, checkout_url=test_checkout_url)
    expect(nav.locator('[data-page="home"]')).to_have_text("Centrum")
    expect(paywall).to_have_attribute("lang", "pl")
    expect(paywall.locator("#hz-paywall-title")).to_have_text("Przejdź na Premium")
    expect(paywall.locator("#hz-offer-weekly-price")).to_contain_text("5,99")
    expect(paywall.locator("#hz-offer-monthly-price")).to_contain_text("14,99")
    expect(paywall.locator("#hz-paywall-payment-note")).to_contain_text("Zakup niedostępny")
    expect(paywall.locator("a[href]")).to_have_count(0)
    expect(paywall.locator("[data-offer-plan=weekly] button")).to_be_disabled()
    expect(paywall.locator("[data-offer-plan=monthly] button")).to_be_disabled()
    assert not page.evaluate("events.some(e=>e.type==='search')")
    assert paywall.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
    if output and width in (1672, 390):
        page.screenshot(path=output / f"paywall-pl-{width}.jpg", quality=80, animations="disabled")

    # Even a tampered offer or an old checkout URL cannot enable payments.
    push("free", 2, settings, checkout_url=test_checkout_url, offer_override={
        "status": "preview", "checkout_enabled": False, "currency": "usd",
        "plans": [{"key": "weekly", "amount_minor": 1, "recurring": False, "duration_hours": 168}],
    })
    expect(paywall.locator("#hz-offer-weekly-price")).to_have_text("—")
    expect(paywall.locator("#hz-offer-monthly-price")).to_have_text("—")
    expect(paywall.locator("#hz-offer-saving")).to_be_hidden()
    expect(paywall.locator("a[href]")).to_have_count(0)
    push("free", 2, settings)
    expect(paywall.locator("#hz-offer-weekly-price")).to_contain_text("5,99")
    # Browser Back stays inside the app and restores the original route.
    page.evaluate("document.querySelector('iframe').contentWindow.history.back()")
    expect(paywall).to_be_hidden()
    expect(frame.locator("#bestbets-centre")).to_be_visible()
    if touch:
        frame.locator("#hz-mobile-more-trigger").click()
        frame.locator("#hz-mobile-offer").click()
    else:
        premium.click()
    expect(paywall).to_be_visible()
    # Role elevation closes a public purchase offer without running analysis.
    push("premium", 3, settings, checkout_url=test_checkout_url)
    expect(paywall).to_be_hidden()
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
    (games if games.is_visible() else frame.locator('#stage > aside [data-page="games"]')).click()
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
        "id": GAME["id"], "source": "ESPN",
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
