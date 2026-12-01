"""Exercise the shipped component in an iframe with explicitly synthetic data."""

import argparse
from functools import lru_cache, partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import mimetypes
import subprocess
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
VIEWPORTS = ((1703, 923), (360, 800), (390, 844), (430, 932), (768, 1024), (769, 1024), (844, 390))
TODAY = "2026-11-27"
TOMORROW = "2026-11-28"
FEATURE_ID = "990000014"


def game(game_id, day, away, home, state="scheduled", scores=(None, None), hour="02"):
    return {"id": game_id, "day": day, "start": f"{day}T{hour}:00:00+01:00",
            "away": away, "home": home, "state": state,
            "away_score": scores[0], "home_score": scores[1]}


def snapshot():
    history = [game(f"99000000{i}", f"2026-11-{22+i}", "MIA", "BOS", "final",
                    (101, 95) if i % 2 else (95, 101)) for i in range(5)]
    other = game("990000013", TOMORROW, "BOS", "ATL", hour="04")
    feature = game(FEATURE_ID, TOMORROW, "MIA", "NYK")
    later = [game(f"99000002{i}", TOMORROW, away, home, hour=f"0{5+i}")
             for i, (away, home) in enumerate((("DET", "BKN"), ("LAL", "PHI"), ("MIN", "UTA")))]
    injury = {"name": "Synthetic Athlete With a Very Long Name", "team": "MIA",
              "note": "Fixture", "status": "Out", "badge": "OUT", "tone": "out"}
    form = [{"team": code, "wins": 10 + i, "losses": 5, "sample": 15, "record_verified": True}
            for i, code in enumerate(("MIA", "NYK", "BOS"))]
    leaders = [{"detail_key": str(i + 1) * 64, "name": name, "team": "MIA", "opponent": "BOS",
                "value": value, "market": market, "date": "2026-11-26", "athlete_id": f"99000010{i}"}
               for i, (name, value, market) in enumerate((("Synthetic Leader", 34, "PTS"),
                    ("Synthetic Rebounder", 17, "REB"), ("Synthetic Guard", 12, "AST")))]
    return {"calendar_today": TODAY, "calendar_requested_day": TODAY,
            "calendar_loaded_days": [g["day"] for g in history] + [TODAY, TOMORROW],
            "calendar_games": [other, *history, feature, *later], "games": [],
            "ticker": [feature, other, *later], "form": form[:2], "form_options": form,
            "form_period": "2026/27", "form_available": True,
            "free_leader_day": "2026-11-26",
            "free_leaders": leaders, "players": leaders,
            "injury_watch": {"available": True, "rows": [injury]}, "source": "LOCAL QA FIXTURE"}


@lru_cache(maxsize=64)
def packed_file(path):
    """Only the local sparse checkout needs immutable, unmodified frontend assets."""
    result = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=ROOT, capture_output=True)
    return result.stdout if not result.returncode else None


class ComponentHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            return self.respond(b'''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Centrum QA fixture</title>
                <style>body{margin:0}iframe{display:block;border:0;width:100%;height:100dvh}</style>
                <script>window.qaEvents=[];addEventListener('message',event=>{
                 if(event.data?.type==='streamlit:setComponentValue')qaEvents.push(event.data.value);
                });</script><iframe src="/bestbets_reference_frontend/index.html" title="Centrum"></iframe>''',
                                "text/html; charset=utf-8")
        path = self.path.split("?", 1)[0].lstrip("/")
        if path.startswith("bestbets_reference_frontend/") and "/.." not in path and not (ROOT / path).exists():
            data = packed_file(path)
            if data is not None:
                return self.respond(data, mimetypes.guess_type(path)[0] or "application/octet-stream")
        return super().do_GET()

    def respond(self, data, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        pass


def verify(browser, url, size, output, image_type):
    width, height = size
    mobile = width < 768 or height <= 500
    page = browser.new_page(viewport={"width": width, "height": height}, has_touch=mobile, is_mobile=mobile,
                            timezone_id="Europe/Warsaw", reduced_motion="reduce")
    page.context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
    page.clock.set_fixed_time("2026-11-27T16:00:00Z")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url, wait_until="load")
    frame = page.frame_locator("iframe")
    context = frame.locator("#bestbets-centre")
    feature = frame.locator("#bc-feature-game")
    badge = frame.locator("#bc-premium-active")
    projections = frame.locator("#bc-feature-action")
    discover = frame.locator("[data-centre-discover]:visible")
    data = snapshot()

    def push(role, home, epoch):
        context.evaluate("""(_, data) => window.postMessage({type:'streamlit:render',args:{payload:data}}, '*')""",
                         {"home": home, "auth": {"role": role, "logged_in": role != "guest",
                                                   "configured": True, "session_epoch": epoch},
                          "premium_simulation": {"entitled": role in ("premium", "admin")}})

    def capture(role):
        if output:
            context.evaluate("() => scrollTo(0,0)")
            options = {"quality": 62} if image_type == "jpeg" else {}
            page.screenshot(path=output / f"{width}x{height}-{role}.{image_type}", animations="disabled", **options)

    def activate(control):
        control.tap() if mobile else control.click()

    push("guest", data, 1)
    expect(context).to_be_visible()
    expect(discover).to_be_visible()
    expect(context.locator(".bc-bottom")).to_have_count(0)
    expect(frame.locator("#bc-games-list")).to_contain_text("Najbliższy")
    expect(feature).to_contain_text("MIA")
    expect(feature).to_contain_text("NYK")
    expect(feature.locator("time")).to_have_attribute("datetime", f"{TOMORROW}T02:00:00+01:00")
    expect(frame.locator(".bc-pick-tag").first).to_have_text("34 PTS")
    expect(frame.locator(".bc-form-l5").first).to_have_text("PWPWP")
    expect(frame.locator(".bc-injury-name strong")).to_have_text("Synthetic Athlete With a Very Long Name")
    expect(frame.locator(".bc-ticker-live-label")).to_have_count(0)
    assert context.evaluate("() => document.documentElement.scrollWidth <= innerWidth+1")
    if mobile:
        expect(frame.locator("#hz-mobile-nav")).to_be_visible()
    push("free", data, 2)
    expect(badge).to_be_hidden()
    expect(projections).to_be_hidden()
    capture("free")
    activate(discover)
    expect(frame.locator("#hz-paywall-dialog")).to_be_visible()
    activate(frame.locator("#hz-paywall-close"))

    if size == VIEWPORTS[0]:
        finished = game("990000016", TODAY, "MIA", "NYK", "final", (91, 107))
        live = {**game("990000017", TODAY, "BOS", "ATL", "live", (46, 30)), "status": "Q2 5:00"}
        push("free", {**data, "calendar_games": [finished, live, *data["calendar_games"]], "ticker": [live]}, 2)
        expect(frame.locator(".bc-winner")).to_contain_text("NYK")
        expect(frame.locator(".bc-ticker-live-label")).to_have_count(1)
        activate(frame.locator(".bc-pick[data-centre-free-key]").first)
        expect(frame.locator("#bc-dialog-title")).to_contain_text("Synthetic Leader")
        page.keyboard.press("Escape")
        for team in ("MIA", "NYK"):
            activate(frame.locator(f'#bc-forms [data-centre-favorite="{team}"]'))
        activate(frame.locator("#bc-form-toggle"))
        activate(frame.locator('#bc-form-picker [data-centre-favorite="BOS"]'))
        expect(frame.locator("#bc-form-picker-hint")).to_contain_text("maksymalnie 2")
        page.keyboard.press("Escape")

    push("premium", data, 3)
    expect(badge).to_be_visible()
    expect(discover).to_have_count(0)
    expect(projections).to_be_visible()
    expect(frame.locator("#hz-admin-nav")).to_be_hidden()
    capture("premium")
    assert not page.evaluate("qaEvents.some(e=>e.type==='search'||e.type==='premium_sim_game')")
    activate(projections)
    expect(frame.locator("#simulations-pane")).to_be_visible()
    expect(frame.locator("#hzm-match-picker-label")).to_have_text("MIA – NYK")
    expect(frame.locator("#hzm-day-input")).to_have_value(TOMORROW)
    assert not page.evaluate("qaEvents.some(e=>e.type==='search')")

    home = frame.locator('#hz-mobile-nav [data-page="home"]' if mobile else 'aside [data-page="home"]')
    activate(home)
    push("admin", data, 4)
    expect(badge).to_be_visible()
    expect(projections).to_be_visible()
    expect(frame.locator("#hz-admin-nav")).not_to_have_attribute("hidden", "")
    push("guest", {**data, "stale": True}, 5)
    expect(badge).to_be_hidden()
    expect(projections).to_be_hidden()
    expect(frame.locator("#hz-admin-nav")).to_have_attribute("hidden", "")
    expect(feature).to_contain_text("niedostępny")
    assert not errors, errors
    page.close()


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--format", choices=("png", "jpeg"), default="png")
    cli.add_argument("--viewport", action="append", help="Limit to a WIDTHxHEIGHT viewport")
    args = cli.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    sizes = [tuple(map(int, size.split("x"))) for size in args.viewport] if args.viewport else VIEWPORTS
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(ComponentHandler, directory=ROOT)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as pw:
            browser = getattr(pw, args.browser).launch()
            for size in sizes:
                verify(browser, f"http://127.0.0.1:{server.server_port}/", size, args.output, args.format)
                print(f"{args.browser} {size[0]}x{size[1]} ok", flush=True)
            browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
