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

    def push(role, epoch, settings=None):
        page.evaluate("""packet=>document.querySelector('iframe').contentWindow.postMessage(
            {type:'streamlit:render',args:{payload:packet}}, location.origin)""", {
            "auth": {"role": role, "logged_in": role != "guest", "session_epoch": epoch},
            "display_preferences": settings,
            "home": {"calendar_today": DAY, "calendar_loaded_days": [DAY], "calendar_games": [GAME],
                     "games": [GAME], "ticker": [GAME], "source": "Synthetic fixture"},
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

    push("guest", 1)
    open_preferences()
    expect(preview).to_have_text("Asia/Tokyo")
    expect(dialog.locator("#hza-display-language-label")).to_have_text("Date and time language")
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
    push("free", 4)
    expect(dialog).to_be_hidden()
    open_preferences()
    expect(zone).to_have_value("")
    push("guest", 5)
    expect(dialog).to_be_hidden()
    open_preferences()
    expect(zone).to_have_value("America/Los_Angeles")
    assert page.evaluate("events.filter(e=>e.type==='display_preferences').length===1")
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
