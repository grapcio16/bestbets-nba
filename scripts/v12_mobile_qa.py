"""Run the shipped UI with synthetic component data and capture regression evidence."""

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import sys
from threading import Thread

from PIL import Image, ImageChops
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOBILE = [(360, 800), (390, 844), (430, 932), (768, 1024), (844, 390)]
DESKTOP = [(769, 1024), (1231, 691), (1672, 941)]
ROUTES = {
    "home": ("#bestbets-centre", ".bc-disclaimer"),
    "props": ("#hero", "#take"),
    "games": ("#schedule-pane", ".hzv-standing-card"),
    "simulations": ("#simulations-pane", "#hzm-lab-main"),
    "players": ("#hzp-players-pane", ".hzp-bottom-card"),
    "teams": ("#hzt-teams-pane", ".hzt-pagination"),
    "settings": ("#hz-account", ".hza-support"),
    "admin": ("#hz-admin-pane", "#hz-admin-dashboard"),
}


def fixture():
    sys.path.insert(0, str(ROOT))
    from test_simulation_lab_six_views_responsive import payload

    data = payload()
    data["auth"] = {"role": "admin"}
    data["player"] = {
        "name": "Synthetic Athlete One", "team": "NYK", "opponent": "BOS",
        "season": "2026-27", "market": "PTS", "line": 25.5, "side": "OVER",
        "games": [
            {"date": f"2026-11-{i + 10:02}", "opponent": "BOS",
             "PTS": 18 + i, "REB": 4, "AST": 5, "venue": "HOME"}
            for i in range(10)
        ],
    }
    return data


class RequestHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def open_frontend(context, base_url, data):
    page = context.new_page()
    page.set_default_timeout(4000)
    context.route("**/*", lambda route: (
        route.continue_() if route.request.url.startswith(base_url) else route.abort()
    ))
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.set_fixed_time("2026-11-23T15:00:00Z")
    page.goto(base_url + "bestbets_reference_frontend/index.html", wait_until="load")
    page.evaluate(
        """data => window.postMessage({type:'streamlit:render',args:{payload:data}}, '*')""", data
    )
    expect(page.locator("#hz-admin-nav")).not_to_have_attribute("hidden", "")
    return page, errors


def navigate(page, route, mobile):
    if not mobile:
        page.locator(f'aside button[data-page="{route}"]').click()
    elif route in ("home", "props", "games", "simulations"):
        page.locator(f'#hz-mobile-nav button[data-page="{route}"]').tap()
    else:
        page.locator("#hz-mobile-more-trigger").tap()
        page.locator(f'#hz-mobile-more-panel button[data-page="{route}"]').tap()
    expect(page.locator(ROUTES[route][0])).to_be_visible()


def screenshot(page, output, name):
    return page.screenshot(path=output / f"{name}.png", animations="disabled")


def check_mobile(page, size, width, height, output):
    nav = page.locator("#hz-mobile-nav")
    expect(nav).to_be_visible()
    expect(page.locator("aside").first).to_be_hidden()
    assert nav.locator("small").all_text_contents() == ["Centrum", "Props", "Mecze", "Symulacje", "Więcej"]
    box = nav.bounding_box()
    assert abs(box["y"] + box["height"] - height) <= 1, box
    for button in nav.locator("button").all():
        rect = button.bounding_box()
        assert min(rect["width"], rect["height"]) >= 44, rect

    page.locator("#hz-mobile-more-trigger").tap()
    expect(page.locator("#hz-mobile-more-panel")).to_be_visible()
    screenshot(page, output, f"more-{size}")
    page.keyboard.press("Escape")
    expect(page.locator("#hz-mobile-more-panel")).to_be_hidden()
    metrics = {}
    for route, (_, last) in ROUTES.items():
        navigate(page, route, mobile=True)
        screenshot(page, output, f"{route}-{size}")
        position = page.evaluate("""selector => {
            const target = document.querySelector(selector);
            const nav = document.querySelector('#hz-mobile-nav');
            const scroller = document.querySelector('#app-shell');
            const {scrollWidth:width, scrollHeight:height} = scroller;
            scroller.scrollTop=height;
            const y = scroller.scrollTop;
            target.scrollIntoView({block:"center"});
            const rect = target.getBoundingClientRect();
            return {width,height,y,
                reachable:rect.bottom>0 && rect.top<nav.getBoundingClientRect().top};
        }""", last)
        assert position["width"] <= width + 1, (route, position)
        assert position["reachable"], (route, position)
        if position["height"] > height + 1:
            assert position["y"] > 0, (route, position)
        page.evaluate("document.querySelector('#app-shell').scrollTop=0")
        assert page.evaluate("document.querySelector('#app-shell').scrollTop") == 0, route
        metrics[route] = position

    navigate(page, "props", mobile=True)
    page.locator("#props-help-trigger").tap()
    expect(page.locator("#props-help-panel")).to_be_visible()
    screenshot(page, output, f"props-help-{size}")
    page.locator("#props-help-close").tap()
    expect(page.locator("#market-group")).to_have_count(0)
    market = page.locator('.tab-control [data-market="REB"]')
    market.tap()
    expect(market).to_have_attribute("aria-pressed", "true")
    expect(market).to_have_accessible_name("REB — Zbiórki")
    expect(page.locator('.tab-control [data-market="PTS"]')).to_have_attribute("aria-pressed", "false")
    page.locator('[data-period="L10"]').tap()
    expect(page.locator("#chart-svg .bb-plot-bar")).to_have_count(10)
    scroller = page.locator("#props-chart-scroll")
    plot = scroller.evaluate("""e => ({
        visible: e.clientWidth, content: e.scrollWidth, left: e.scrollLeft,
        viewport: innerWidth, document: document.documentElement.scrollWidth,
        overflow: getComputedStyle(e).overflowX
    })""")
    assert 0 < plot["visible"] <= width + 1, ("chart viewport", plot)
    assert plot["document"] <= width + 1, ("chart must not widen page", plot)
    assert plot["overflow"] == "auto", ("chart scroll container", plot)
    expect(page.locator("#chart-svg .bb-plot-date").first).to_have_attribute("font-size", "12")
    if plot["content"] > plot["visible"] + 1:
        scroller.evaluate("e => e.scrollLeft = 0")
        assert scroller.evaluate("e => e.scrollLeft") == 0, "earliest chart game must be reachable"
        page.locator("#chart-svg .bb-plot-bar").last.scroll_into_view_if_needed()
        assert scroller.evaluate("e => e.scrollLeft") > 0, "latest chart game must be reachable"
        assert page.evaluate("document.documentElement.scrollWidth") <= width + 1, "scroll must remain local"
    if width <= 430:
        assert plot["content"] > plot["visible"] + 1, ("narrow L10 chart must scroll", plot)
    expect(nav).to_be_visible()
    metrics["props_chart"] = plot
    return metrics


def compare_desktop(pages, size, output):
    comparisons = {}
    for route in ROUTES:
        captures = {}
        for label, page in pages.items():
            expect(page.locator("#hz-mobile-nav")).to_be_hidden()
            navigate(page, route, mobile=False)
            # Visibility can precede composition on a cold Chromium runner.
            page.evaluate("""async () => {
                await document.fonts.ready;
                await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            }""")
            captures[label] = screenshot(page, output, f"{label}-{route}-{size}")
        baseline, candidate = (
            Image.open(BytesIO(captures[label])).convert("RGB")
            for label in ("baseline", "candidate")
        )
        if baseline.size != candidate.size:
            comparisons[route] = {"status": "different", "baseline_size": baseline.size,
                                  "candidate_size": candidate.size}
            continue
        diff = ImageChops.difference(baseline, candidate)
        delta = diff.getbbox()
        comparisons[route] = {"status": "pixel-identical" if delta is None else "different",
                              "bbox": delta}
        if delta is not None:
            diff.save(output / f"diff-{route}-{size}.png")
    return comparisons


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)

    sources = {"candidate": ROOT, "baseline": args.baseline.resolve()}
    servers = {
        name: ThreadingHTTPServer(("127.0.0.1", 0), partial(RequestHandler, directory=path))
        for name, path in sources.items()
    }
    for server in servers.values():
        Thread(target=server.serve_forever, daemon=True).start()
    data = fixture()
    results, failures = {}, []
    with sync_playwright() as playwright:
        browser = getattr(playwright, args.browser).launch()
        for width, height in MOBILE + DESKTOP:
            size = f"{width}x{height}"
            mobile = (width, height) in MOBILE
            contexts, pages, errors = [], {}, {}
            try:
                # Compare the original Polish UI. The locale matrix is checked separately.
                for label in ("candidate",) if mobile else ("baseline", "candidate"):
                    context = browser.new_context(
                        viewport={"width": width, "height": height},
                        has_touch=mobile, is_mobile=mobile, reduced_motion="reduce", locale="pl-PL",
                    )
                    contexts.append(context)
                    pages[label], errors[label] = open_frontend(
                        context, f"http://127.0.0.1:{servers[label].server_port}/", data
                    )
                results[size] = (
                    check_mobile(pages["candidate"], size, width, height, args.output) if mobile else
                    compare_desktop(pages, size, args.output)
                )
                assert not any(errors.values()), errors
                if not mobile:
                    changed = {route: result for route, result in results[size].items()
                               if result["status"] != "pixel-identical"}
                    if changed:
                        failures.append({"viewport": size, "error": "Desktop pixels differ; review required",
                                         "routes": changed})
            except Exception as error:
                failures.append({"viewport": size, "error": str(error) or repr(error),
                                 "type": type(error).__name__})
                for label, page in pages.items():
                    screenshot(page, args.output, f"failure-{label}-{size}")
            finally:
                for context in contexts:
                    context.close()
        browser.close()
    report = {"browser": args.browser, "results": results, "failures": failures}
    (args.output / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
