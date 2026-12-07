"""Exercise the shipped Model Performance iframe with synthetic reports only."""
import argparse
import mimetypes
import re
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from test_results_distributions_premium_browser import fixture

ROOT = Path(__file__).parent.resolve()
FRONTEND = ROOT / "bestbets_reference_frontend"
ORIGIN = "http://hoopzaro-admin.test"
OUTPUT = ROOT / "test-results" / "backtest-premium-v2"
SIZES = ((1672, 941), (390, 844), (844, 390))
HOST = """<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{margin:0}iframe{border:0;width:100%;height:100dvh;display:block}</style>
<iframe title="Hoopzaro" src="/index.html"></iframe><script>
window.events=[];
window.addEventListener("message", event=>{
  if(event.source===document.querySelector("iframe").contentWindow &&
      event.data?.type==="streamlit:setComponentValue")window.events.push(event.data.value);
});
</script>"""


def serve(route):
    url = urlsplit(route.request.url)
    path = (FRONTEND / url.path.lstrip("/")).resolve()
    if url.netloc != "hoopzaro-admin.test":
        route.abort()
    elif url.path == "/":
        route.fulfill(content_type="text/html", body=HOST)
    elif path.is_relative_to(FRONTEND) and path.is_file():
        route.fulfill(content_type=mimetypes.guess_type(path)[0] or "application/octet-stream",
                      body=path.read_bytes())
    else:
        route.fulfill(status=404)


def fake_report():
    return {
        "season": "2026-27",
        "games": 20,
        "max_games": 40,
        "first_game": "2026-10-25",
        "last_game": "2026-11-20",
        "as_of_utc": "2026-11-23T12:00:00Z",
        "limitation": (
            "Weryfikacja offline tylko na ukończonych meczach. "
            "Nie odtworzono historycznej dostępności składów."
        ),
        "models": [
            {"key": "old", "total_mae": 15.4, "team_mae": 10.9,
             "winner_accuracy_pct": 50.0, "brier": 0.2701},
            {"key": "new", "total_mae": 13.7, "team_mae": 9.0,
             "winner_accuracy_pct": 55.0, "brier": 0.2421},
            {"key": "enriched", "total_mae": 11.8, "team_mae": 7.7,
             "winner_accuracy_pct": 60.0, "brier": 0.2204},
            {"key": "v75", "total_mae": 10.1, "team_mae": 7.0,
             "winner_accuracy_pct": 65.0, "brier": 0.2022},
        ],
    }


def verify(browser, width, height, output, extension):
    mobile = width <= 768 or height <= 500
    page = browser.new_page(viewport={"width": width, "height": height},
                            is_mobile=mobile, has_touch=mobile, device_scale_factor=1)
    page.route("**/*", serve)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.clock.set_fixed_time("2026-11-23T12:00:00Z")
    page.goto(ORIGIN)
    frame = page.frame_locator("iframe")
    pane = frame.locator("#hz-admin-pane")
    run = pane.locator("#hzm-backtest-run")
    report = fake_report()
    tracker = {"season": "2026-27", "models": [{
        "id": "qa-model", "label": "Tracker fixture", "snapshots": 22, "settled": 20,
        "metrics": {"games": 20, "winner_accuracy": .65, "total_mae": 10.1},
    }]}
    data = fixture()

    def push(role, epoch, backtest=None, prospective=None, backtest_event=None):
        data["auth"] = {"role": role, "logged_in": role != "guest", "session_epoch": epoch}
        data["premium_simulation"]["entitled"] = role in ("premium", "admin")
        data["premium_simulation"]["backtest"] = backtest
        data["admin_backtest"] = backtest
        data["admin_backtest_event"] = backtest_event
        data["admin_report"] = prospective
        page.evaluate("""payload=>document.querySelector('iframe').contentWindow.postMessage(
            {type:'streamlit:render',args:{payload}},location.origin)""", data)

    def events(action):
        return page.evaluate("(action)=>window.events.filter(e=>e.type===action)", action)

    nav = frame.locator('#hz-mobile-nav [data-page="simulations"]')
    if nav.is_visible():
        nav.click()
    else:
        frame.locator('aside [data-page="simulations"]').click()
    attrs = ("results", "players", "scenario", "intelligence", "comparison")
    for epoch, role in enumerate(("guest", "free", "premium"), start=1):
        push(role, epoch, report, tracker)
        for view in attrs:
            tab = frame.locator(f"#hzm-lab-tab-{view}")
            tab.click()
            expect(tab).to_have_attribute("aria-selected", "true")
        expect(frame.locator("#hzm-lab-nav button:visible")).to_have_count(len(attrs))
        expect(frame.locator("#hzm-lab-tab-backtest,#hzm-recent-accuracy")).to_have_count(0)
        expect(pane).to_be_hidden()
        expect(run).to_have_count(0)
        expect(pane.locator(".hz-admin-model")).to_have_count(0)
    assert not events("admin_report") and not events("admin_model_backtest")

    # The iframe accepts data from its host window only.
    frame.locator("body").evaluate("""(body,payload)=>body.ownerDocument.defaultView.postMessage(
      {type:'streamlit:render',args:{payload}},'*')""", {
        **data, "auth": {"role": "admin", "session_epoch": 101},
    })
    expect(frame.locator("#hz-admin-nav")).to_be_hidden()
    expect(frame.locator("#hz-mobile-admin")).to_be_hidden()

    push("admin", 4)
    more = frame.locator("#hz-mobile-more-trigger")
    if more.is_visible():
        more.click()
        frame.locator("#hz-mobile-admin").click()
    else:
        frame.locator("#hz-admin-nav").click()
    expect(pane).to_be_visible()
    expect(pane.locator("#hzm-backtest-games")).to_have_text("—")
    expect(run).to_be_enabled()
    assert not events("admin_model_backtest")
    page.wait_for_function("window.events.some(e=>e.type==='admin_report'&&e.session_epoch===4)")
    run.click()
    page.wait_for_function("window.events.some(e=>e.type==='admin_model_backtest'&&e.session_epoch===4)")
    expect(run).to_be_disabled()
    expect(pane.locator("#hzm-backtest-status")).to_contain_text("Analizowanie")

    # A host update carrying an older result must not acknowledge the new request.
    event_id = events("admin_model_backtest")[0]["id"]
    push("admin", 4, report, tracker, backtest_event="previous-request")
    expect(run).to_be_disabled()
    expect(pane.locator("#hzm-backtest-status")).to_contain_text("Analizowanie")

    push("admin", 4, {**report, "models": []}, backtest_event=event_id)
    expect(pane.locator("#hzm-backtest-status")).to_contain_text("brakujące metryki")
    expect(pane.locator("#hzm-backtest-v75-total")).to_have_text("—")
    expect(run).to_be_enabled()
    push("admin", 4, report, tracker, backtest_event=event_id)
    expect(pane.locator("#hzm-backtest-games")).to_have_text("20 / 40")
    expect(pane.locator("#hzm-backtest-season")).to_have_text("2026-27")
    expect(pane.locator("#hzm-backtest-range")).to_contain_text("2026-10-25")
    expect(pane.locator("#hzm-backtest-v75-total")).to_have_text("10,1")
    expect(pane.locator("#hzm-backtest-v75-accuracy")).to_have_text("65,0%")
    expect(pane.locator("#hzm-backtest-v75-brier")).to_have_text("0,2022")
    expect(pane.locator("#hzm-backtest-status")).to_contain_text("Walk-forward gotowy")
    expect(pane.locator(".hzm-backtest-roi")).to_contain_text("wynik niedostępny")
    expect(pane.locator("#hzm-backtest-caveat")).to_contain_text("Nie odtworzono")
    expect(pane.locator(".hz-admin-model")).to_contain_text("Tracker fixture")
    expect(pane.locator(".hz-admin-meta")).to_contain_text("ROI niedostępne")
    assert pane.locator("#hzm-backtest-panel").evaluate("""e=>{
      const bounds=e.getBoundingClientRect();
      return bounds.left>=-1&&bounds.right<=innerWidth+1&&e.scrollWidth<=e.clientWidth+1;
    }"""), (width, height)
    caveat = pane.locator("#hzm-backtest-caveat")
    caveat.scroll_into_view_if_needed()
    expect(caveat).to_be_in_viewport()
    pane.locator("h1").scroll_into_view_if_needed()
    if output:
        options = {"quality": 78} if extension == "jpg" else {}
        page.screenshot(path=output / f"admin-model-performance-{width}.{extension}", **options)

    push("admin", 5)
    expect(pane.locator("#hzm-backtest-games")).to_have_text("—")
    expect(pane.locator(".hz-admin-model")).to_have_count(0)
    push("premium", 5, report, tracker)
    expect(pane).to_be_hidden()
    expect(run).to_have_count(0)
    expect(pane.locator(".hz-admin-model")).to_have_count(0)
    assert len(events("admin_model_backtest")) == 1
    assert not errors, errors
    page.close()


def run(engine="chromium", output=OUTPUT, extension="png", sizes=SIZES):
    if output:
        output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = getattr(playwright, engine).launch()
        for width, height in sizes:
            verify(browser, width, height, output, extension)
        browser.close()
    print(f"{engine}: four roles, five simulation views, private Model Performance x {len(sizes)} sizes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--extension", choices=("png", "jpg"), default="png")
    args = parser.parse_args()
    run(args.browser, args.output, args.extension)


if __name__ == "__main__":
    main()
