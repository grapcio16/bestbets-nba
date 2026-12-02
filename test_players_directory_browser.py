"""Browser acceptance of #221 against the real Streamlit iframe with fixture feeds."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
MOBILE = [(360, 800), (390, 844), (430, 932), (768, 1024), (844, 390)]
DESKTOP = [(1231, 691), (1672, 941), (1703, 923), (769, 1024)]
MARKETS = ("PTS", "PRA", "REB", "AST", "MIN", "FG3M", "FG3A")
ATHLETE = "Amari Long-Surname Montgomery"
PLAYER_ID = "90000001"

# Observe the ordinary component protocol. A fixture iframe can also receive
# deliberately stale/forged client requests so server authorization is tested.
BRIDGE_OBSERVER = """
window.fixtureRequests = [];
window.fixturePayload = null;
window.addEventListener("message", event => {
  const data = event.data;
  if (data?.type === "streamlit:setComponentValue") window.fixtureRequests.push(data.value);
  if (data?.type === "streamlit:render") window.fixturePayload = data.args.payload;
});
"""


@contextmanager
def fixture_server(output):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    environment = {**os.environ, "HOOPZARO_LOCAL_PLAYERS_FIXTURE": "1", "PYTHONPATH": str(ROOT)}
    with (output / "streamlit.log").open("w") as log:
        process = subprocess.Popen([
            sys.executable, "-m", "streamlit", "run", str(ROOT / "tests/players_fixture_app.py"),
            "--server.headless=true", "--server.fileWatcherType=none", "--server.address=127.0.0.1",
            f"--server.port={port}", "--browser.gatherUsageStats=false",
        ], cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
        try:
            url = f"http://127.0.0.1:{port}"
            for _ in range(80):
                if process.poll() is not None:
                    raise RuntimeError(f"Streamlit exited. See {log.name}.")
                try:
                    with urlopen(url + "/_stcore/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(.25)
            else:
                raise TimeoutError(f"Streamlit did not start. See {log.name}.")
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def open_app(browser, url, viewport, role, *, drop_event=None, drop_count=0):
    width, height = viewport
    mobile = viewport in MOBILE
    context = browser.new_context(
        viewport={"width": width, "height": height}, has_touch=mobile,
        is_mobile=mobile, reduced_motion="reduce",
    )
    context.route("**/*", lambda route: (
        route.continue_() if route.request.url.startswith(url + "/") else route.abort()
    ))
    if drop_event and drop_count:
        context.add_init_script(f"""
            window.fixtureDropped = 0;
            window.addEventListener("message", event => {{
              if (event.data?.type === "streamlit:setComponentValue" &&
                  event.data?.value?.type === "{drop_event}" &&
                  window.fixtureDropped < {drop_count}) {{
                window.fixtureDropped++;
                event.stopImmediatePropagation();
              }}
            }});
        """)
    context.add_init_script(BRIDGE_OBSERVER)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{url}/?fixture_role={role}", wait_until="domcontentloaded")
    iframe = page.locator('[data-testid="stMain"] iframe').first
    expect(iframe).to_be_visible(timeout=35000)
    frame = iframe.element_handle().content_frame()
    frame.wait_for_function("role => window.fixturePayload?.auth?.role === role", arg=role)
    return context, page, frame, errors


def nav_players(frame):
    nav = frame.locator("#hz-mobile-nav")
    if nav.is_visible():
        nav.locator("#hz-mobile-more-trigger").tap()
        frame.locator('#hz-mobile-more-panel [data-page="players"]').tap()
    else:
        frame.locator('aside [data-page="players"]').click()


def open_mobile_spotlight(frame):
    frame.get_by_role("button", name=f"Pokaż profil zawodnika: {ATHLETE}").tap()


def send(frame, event_type, **values):
    frame.evaluate("""value => parent.postMessage({
       isStreamlitMessage:true, type:"streamlit:setComponentValue", dataType:"json", value
    }, "*")""", {"type": event_type, "id": str(uuid4()), **values})


def check_access(browser, url):
    for role in ("guest", "free"):
        context, page, frame, errors = open_app(browser, url, (390, 844), role)
        try:
            nav_players(frame)
            expect(frame.locator("#hz-paywall-dialog")).to_be_visible()
            expect(frame.locator("#hz-paywall-dialog")).to_contain_text("9.99")
            expect(frame.locator("#hzp-players-pane")).to_be_hidden()
            expect(frame.locator(".hzp-player-row")).to_have_count(0)
            frame.locator("#hz-paywall-close").tap()
            # The public Centre picker remains available to both roles.
            send(frame, "player_catalog")
            frame.wait_for_function("window.fixturePayload?.player_catalog?.players?.length === 7")
            send(frame, "premium_player_catalog")
            send(frame, "premium_player_averages", player_ids=[PLAYER_ID])
            frame.locator('#hz-mobile-nav [data-page="props"]').tap()
            send(frame, "search", player_id=PLAYER_ID, query=f"{ATHLETE} over 3 3PA")
            expect(frame.locator("#hz-paywall-dialog")).to_be_visible()
            payload = frame.evaluate("window.fixturePayload")
            assert payload["premium_player_catalog"] is None
            assert payload["premium_player_averages"] is None
            assert payload["player"] is None
            assert not errors, errors
        finally:
            context.close()


def tap_or_click(locator, mobile):
    if mobile:
        locator.tap()
    else:
        locator.click()


def shorten_transport_timeout(frame):
    # WebSocket and the real Python handler continue without a simulated clock.
    frame.evaluate("""() => {
      const original = window.setTimeout;
      window.setTimeout = (fn, delay, ...args) =>
        original.call(window, fn, delay === 60000 ? 2000 : delay, ...args);
    }""")


def check_catalog_request_recovery(browser, url):
    for dropped in (1, 2):
        context, page, frame, errors = open_app(
            browser, url, (1231, 691), "premium",
            drop_event="premium_player_catalog", drop_count=dropped,
        )
        try:
            shorten_transport_timeout(frame)
            nav_players(frame)
            if dropped == 2:
                expect(frame.locator("#hzp-table-count")).to_have_text("Lista niedostępna", timeout=10000)
                assert page.evaluate("window.fixtureDropped") == 2
                frame.locator("#hzp-refresh").click()
            expect(frame.locator(".hzp-player-row")).to_have_count(7, timeout=10000)
            expect(frame.locator('[data-hzp-market="MIN"] strong')).to_have_text("31,5", timeout=10000)
            assert page.evaluate("window.fixtureDropped") == dropped
            assert not errors, errors
        finally:
            context.close()


def check_history_request_recovery(browser, url):
    for dropped in (1, 2):
        context, page, frame, errors = open_app(
            browser, url, (1231, 691), "premium",
            drop_event="premium_player_averages", drop_count=dropped,
        )
        try:
            shorten_transport_timeout(frame)
            nav_players(frame)
            tile = frame.locator('[data-hzp-market="MIN"]')
            if dropped == 2:
                expect(tile.locator("strong")).to_have_text("—", timeout=10000)
                expect(frame.locator("#hzp-source")).to_contain_text("7 chwilowo niedostępnych")
                assert page.evaluate("window.fixtureDropped") == 2
                frame.locator("#hzp-refresh").click()
            else:
                expect(tile.locator("strong")).to_have_text("…")
                tile.focus()
            expect(tile.locator("strong")).to_have_text("31,5")
            if dropped == 1:
                expect(tile).to_be_focused()
            frame.wait_for_function("window.fixturePayload?.premium_player_averages?.attempted_ids?.length === 7")
            assert page.evaluate("window.fixtureDropped") == dropped
            assert not errors, errors
        finally:
            context.close()


def check_history_controls(frame, market, mobile):
    bars = frame.locator("#chart-svg .bb-plot-bar")
    pushes = frame.locator('#chart-svg .bb-plot-bar[fill="#ffac41"]')
    attempts = market == "FG3A"
    full_count = 10 if attempts else 12
    expect(pushes).to_have_count(2 if attempts else 10)
    expect(frame.locator("#hero-rate")).to_have_text("60%" if attempts else "0%")

    for period, heading in (("L15", "Last 15 Games"), ("2026", "2026 Games"), ("Season", "Season Games")):
        tap_or_click(frame.locator(f'[data-period="{period}"]'), mobile)
        expect(frame.locator("#chart-heading")).to_contain_text(heading)
        expect(bars).to_have_count(full_count)
        expect(pushes).to_have_count(2 if attempts else full_count)

    tap_or_click(frame.locator('[data-venue="HOME"]'), mobile)
    expect(frame.locator("#chart-heading")).to_contain_text("(Home)")
    expect(bars).to_have_count(5 if attempts else 6)
    expect(pushes).to_have_count(0 if attempts else 6)
    expect(frame.locator("#hero-rate")).to_have_text("80%" if attempts else "0%")

    tap_or_click(frame.locator('[data-venue="ALL"]'), mobile)
    expect(frame.locator("#chart-heading")).not_to_contain_text("(Home)")
    expect(bars).to_have_count(full_count)
    tap_or_click(frame.locator('[data-side="UNDER"]'), mobile)
    expect(frame.locator("#hero-rate")).to_have_text("20%" if attempts else "0%")


def check_player_view(browser, url, viewport, output, role="premium"):
    width, height = viewport
    mobile = viewport in MOBILE
    size = f"{width}x{height}"
    context, page, frame, errors = open_app(browser, url, viewport, role)
    try:
        nav_players(frame)
        directory = frame.locator("#hzp-players-pane")
        expect(directory).to_be_visible(timeout=20000)
        expect(directory.get_by_role("heading",name="Zawodnicy",exact=True)).to_be_visible()
        expect(frame.locator("#hzp-source")).to_contain_text("Potwierdzone dane")
        expect(frame.locator(".hzp-player-row")).to_have_count(7)
        player = frame.get_by_role("button", name=f"Pokaż profil zawodnika: {ATHLETE}", include_hidden=True)
        if mobile:
            expect(frame.locator(".hzp-spotlight")).to_be_hidden()
            expect(player.locator(".hzp-stat-primary")).to_have_text("25,5")
            name = player.locator(".hzp-player-identity strong")
            expect(name).to_have_text(ATHLETE)
            assert name.evaluate("""element => {
                const style = getComputedStyle(element);
                return style.textOverflow === 'ellipsis' && style.whiteSpace === 'nowrap';
            }""")
            assert player.evaluate("""row => {
                const name = row.querySelector('.hzp-player-identity');
                const next = row.querySelector('.hzp-player-team');
                return name.getBoundingClientRect().right <= next.getBoundingClientRect().left + 1;
            }""")
            page.screenshot(path=output / f"{size}-{role}-directory.png")
            columns = player.evaluate("""row => [...row.children]
                .filter(cell => cell.getClientRects().length)
                .map(cell => {
                    const r = cell.getBoundingClientRect();
                    return r.x + r.width / 2;
                })""")
            assert len(columns) == 6 and all(a < b for a, b in zip(columns, columns[1:])), columns
        tap_or_click(player, mobile)
        expect(frame.locator(".hzp-spotlight-identity h2")).to_have_text(ATHLETE)
        expect(frame.locator('#hzp-spotlight-body [data-hzp-market="MIN"] strong')).to_have_text("31,5")
        expect(frame.locator(".hzp-spotlight-note")).to_contain_text("dane testowe")
        expect(frame.locator(".hzp-player-avatar img")).to_have_count(0)
        expect(frame.locator(".hzp-table-header")).to_contain_text("MIN")
        expect(player).to_have_attribute("aria-pressed", "true")
        assert frame.locator(".hzp-spotlight-secondary button").evaluate_all(
            "tiles => tiles.map(tile => tile.dataset.hzpMarket)"
        ) == ["PRA", "REB", "AST", "MIN", "FG3M", "FG3A"]
        assert frame.evaluate("document.documentElement.scrollWidth === innerWidth")
        nav = frame.locator("#hz-mobile-nav")
        if mobile:
            expect(nav).to_be_visible()
            labels = nav.locator("small").all_text_contents()
            assert labels == ["Centrum", "Props", "Mecze", "Symulacje", "Więcej"]
            expect(frame.locator(".hzp-table-card")).to_be_hidden()
            expect(frame.locator("#hzp-back")).to_be_focused()
            assert frame.evaluate("scrollY") == 0
            page.screenshot(path=output / f"{size}-{role}-spotlight.png")
            cta = frame.locator("#hzp-cta")
            cta.scroll_into_view_if_needed()
            cta_box = cta.bounding_box()
            assert cta_box["y"] + cta_box["height"] <= nav.bounding_box()["y"] + 2
            frame.evaluate("scrollTo(0,0)")
            assert frame.evaluate("scrollY") == 0
        else:
            expect(nav).to_be_hidden()
            left = frame.locator(".hzp-table-card").bounding_box()
            right = frame.locator(".hzp-spotlight").bounding_box()
            assert right["x"] > left["x"] + left["width"], (left, right)
            cta = frame.locator("#hzp-cta").bounding_box()
            assert cta and cta["y"] + cta["height"] <= height, cta
            page.screenshot(path=output / f"{size}-{role}-directory.png")

        dialog = frame.locator("#hzp-props-dialog")
        cancel = dialog.get_by_role("button", name="Anuluj")
        close = dialog.get_by_role("button", name="Zamknij")
        confirm = dialog.get_by_role("button", name="Przejdź do Player Props")
        for market in MARKETS:
            tile = frame.locator(f'[data-hzp-market="{market}"]')
            if market == "PTS" and not mobile:
                tile.focus()
                page.keyboard.press("Enter")
            else:
                tap_or_click(tile, mobile)
            expect(dialog).to_be_visible()
            expect(dialog).to_contain_text(ATHLETE)
            label = {"FG3M": "3PM", "FG3A": "3PA"}.get(market, market)
            expect(frame.locator("#hzp-props-selection")).to_have_text(f"{ATHLETE} · {label}")
            center = dialog.evaluate("""node => {
                const r = node.getBoundingClientRect();
                return [r.x + r.width/2 - innerWidth/2, r.y + r.height/2 - innerHeight/2];
            }""")
            assert max(map(abs, center)) <= 2, (size, center)
            if market == "FG3A":
                page.screenshot(path=output / f"{size}-{role}-dialog.png")
            if market == "PTS":
                if not mobile:
                    expect(cancel).to_be_focused()
                    page.keyboard.press("Shift+Tab")
                    expect(close).to_be_focused()
                    page.keyboard.press("Tab")
                    expect(cancel).to_be_focused()
                    page.keyboard.press("Tab")
                    expect(confirm).to_be_focused()
                page.keyboard.press("Escape")
            elif market == "PRA":
                tap_or_click(close, mobile)
            else:
                tap_or_click(cancel, mobile)
            expect(dialog).to_be_hidden()
            expect(tile).to_be_focused()
            expect(directory).to_be_visible()

        selected = "MIN" if role == "admin" else "FG3A"
        tile = frame.locator(f'[data-hzp-market="{selected}"]')
        if mobile:
            tile.tap()
            confirm.tap()
        else:
            tile.focus()
            page.keyboard.press("Space")
            expect(cancel).to_be_focused()
            page.keyboard.press("Tab")
            expect(confirm).to_be_focused()
            page.keyboard.press("Enter")
        expect(frame.locator("#query")).to_have_value(ATHLETE)
        expect(frame.locator("#market")).to_have_value(selected)
        expect(frame.locator("#line")).to_have_value("")
        expect(frame.locator("#side-group button.on")).to_have_count(0)
        expect(frame.locator("#chart-svg .bb-plot-bar")).to_have_count(0)
        frame.locator("#query").press("Enter")
        expect(frame.locator("#notice")).to_contain_text("Wybierz Over lub Under")
        assert page.evaluate("!window.fixtureRequests.some(event => event?.type === 'search')")

        line = "31.5" if role == "admin" else "3"
        frame.locator("#line").fill(line)
        tap_or_click(frame.locator('[data-side="OVER"]'), mobile)
        tap_or_click(frame.locator("#search-btn"), mobile)
        frame.wait_for_function(
            """([id, market]) => window.fixturePayload?.player?.id === id &&
                window.fixturePayload.player.market === market""",
            arg=[PLAYER_ID, selected], timeout=20000,
        )
        query_event = page.evaluate("window.fixtureRequests.filter(event => event?.type === 'search').at(-1)")
        assert query_event["player_id"] == PLAYER_ID, query_event
        expect(frame.locator("#chart-svg .bb-plot-bar")).to_have_count(10)
        expect(frame.locator("#hero-defense")).to_have_text("—")
        if role == "admin" or viewport == (390, 844):
            check_history_controls(frame, selected, mobile)
            assert page.evaluate("window.fixtureRequests.filter(event => event?.type === 'search').length") == 1
        tap_or_click(frame.locator('[data-venue="AWAY"]'), mobile)
        expect(frame.locator("#chart-svg .bb-plot-bar")).to_have_count(5 if role == "premium" else 6)
        tap_or_click(frame.locator('[data-period="L5"]'), mobile)
        expect(frame.locator("#chart-svg .bb-plot-bar")).to_have_count(5)
        page.screenshot(path=output / f"{size}-{role}-props.png")
        assert not errors, errors
    finally:
        context.close()


def check_all_market_redirects(browser, url):
    context, page, frame, errors = open_app(browser, url, (390, 844), "premium")
    try:
        dialog = frame.locator("#hzp-props-dialog")
        for index, market in enumerate(MARKETS):
            nav_players(frame)
            open_mobile_spotlight(frame)
            frame.locator(f'[data-hzp-market="{market}"]').tap()
            dialog.get_by_role("button", name="Przejdź do Player Props").tap()
            expect(frame.locator("#query")).to_have_value(ATHLETE)
            expect(frame.locator("#market")).to_have_value(market)
            expect(frame.locator("#line")).to_have_value("")
            expect(frame.locator("#side-group button.on")).to_have_count(0)
            expect(frame.locator("#chart-svg .bb-plot-bar")).to_have_count(0)
            assert page.evaluate("window.fixtureRequests.filter(event => event?.type === 'search').length") == index

            frame.locator("#line").fill("10")
            frame.locator('[data-side="OVER"]').tap()
            frame.locator("#search-btn").tap()
            frame.wait_for_function(
                """([id, market]) => window.fixturePayload?.player?.id === id &&
                    window.fixturePayload.player.market === market""",
                arg=[PLAYER_ID, market], timeout=20000,
            )
            searches = page.evaluate("window.fixtureRequests.filter(event => event?.type === 'search')")
            assert len(searches) == index + 1
            assert searches[-1]["player_id"] == PLAYER_ID
        assert not errors, errors
    finally:
        context.close()


def check_edit_after_redirect(browser, url):
    context, page, frame, errors = open_app(browser, url, (390, 844), "premium")
    try:
        nav_players(frame)
        open_mobile_spotlight(frame)
        frame.locator('[data-hzp-market="FG3A"]').tap()
        frame.locator("#hzp-props-dialog").get_by_role("button", name="Przejdź do Player Props").tap()
        search = frame.locator("#query")
        expect(search).to_have_value(ATHLETE)
        expect(frame.locator("#market")).to_have_value("FG3A")
        edited = "Ivana Test-Smith over 30.5 MIN"
        search.fill(edited)
        assert page.evaluate("!window.fixtureRequests.some(event => event?.type === 'search')")
        search.press("Enter")
        frame.wait_for_function(
            """() => window.fixturePayload?.player?.id === '90000002' &&
                window.fixturePayload.player.market === 'MIN'"""
        )
        requests = page.evaluate("window.fixtureRequests.filter(event => event?.type === 'search')")
        assert len(requests) == 1 and requests[0]["query"] == edited
        assert requests[0].get("player_id") is None, requests
        assert not errors, errors
    finally:
        context.close()


def check_rotation(browser, url, output):
    context, page, frame, errors = open_app(browser, url, (390, 844), "premium")
    try:
        nav_players(frame)
        open_mobile_spotlight(frame)
        tile = frame.locator('[data-hzp-market="MIN"]')
        expect(tile.locator("strong")).to_have_text("31,5")
        tile.tap()
        dialog = frame.locator("#hzp-props-dialog")
        expect(dialog).to_be_visible()

        for width, height in ((844, 390), (390, 844)):
            page.set_viewport_size({"width": width, "height": height})
            frame.wait_for_function("""([width, height]) => {
                const dialog = document.getElementById("hzp-props-dialog");
                const rect = dialog.getBoundingClientRect();
                return dialog.open && innerWidth === width && Math.abs(innerHeight - height) <= 5 &&
                    Math.abs(rect.x + rect.width / 2 - innerWidth / 2) <= 2 &&
                    Math.abs(rect.y + rect.height / 2 - innerHeight / 2) <= 2 &&
                    document.documentElement.scrollWidth === innerWidth;
            }""", arg=[width, height])
            expect(frame.locator("#hzp-props-selection")).to_have_text(f"{ATHLETE} · MIN")
            expect(dialog.get_by_role("button", name="Przejdź do Player Props")).to_be_in_viewport()
            page.screenshot(path=output / f"rotation-{width}x{height}-dialog.png")

        dialog.get_by_role("button", name="Anuluj").tap()
        expect(tile).to_be_focused()
        expect(frame.locator("#hzp-players-pane")).to_be_visible()
        assert page.evaluate("!window.fixtureRequests.some(event => event?.type === 'search')")
        assert not errors, errors
    finally:
        context.close()


def check_mobile_spotlight_navigation(browser, url):
    context, page, frame, errors = open_app(browser, url, (844, 390), "premium")
    try:
        nav_players(frame)
        search = frame.locator("#hzp-search")
        results = frame.locator(".hzp-player-row")
        table = frame.locator(".hzp-table-card")
        profile = frame.locator("#hzp-spotlight-body")
        back = frame.locator("#hzp-back")
        expect(results).to_have_count(7)
        frame.wait_for_function("window.fixturePayload?.premium_player_averages?.attempted_ids?.length === 7")
        search.fill("a")
        expect(results).to_have_count(5)
        row = results.last
        expect(row).to_have_attribute("data-player-key", "90000007")
        frame.evaluate("scrollTo(0,document.documentElement.scrollHeight)")
        row.scroll_into_view_if_needed()
        before = frame.evaluate("scrollY")
        assert before > 0
        catalog_events = page.evaluate("window.fixtureRequests.filter(e => e?.type === 'premium_player_catalog').length")
        row.tap()
        expect(profile).to_have_attribute("data-player-key", "90000007")
        expect(profile.get_by_role("heading", name="Jordan Hill")).to_be_visible()
        expect(table).to_be_hidden()
        back.tap()
        expect(row).to_be_focused()
        expect(search).to_have_value("a")
        frame.wait_for_function("y => Math.abs(scrollY - y) <= 2", arg=before)

        row.tap()
        for width in (768, 769, 768):
            page.set_viewport_size({"width": width, "height": 844})
            if width <= 768:
                expect(table).to_be_hidden()
                expect(back).to_be_visible()
            else:
                expect(table).to_be_visible()
                expect(back).to_be_hidden()
            expect(profile).to_have_attribute("data-player-key", "90000007")
        frame.locator('[data-hzp-market="MIN"]').tap()
        dialog = frame.locator("#hzp-props-dialog")
        expect(dialog).to_be_visible()
        # Traverse the joint session history through the top-level page. The
        # iframe entry does not produce a main-document navigation event.
        page.evaluate("history.back()")
        expect(dialog).to_be_hidden()
        expect(table).to_be_visible()
        expect(row).to_be_focused()
        expect(search).to_have_value("a")
        team = frame.locator("#hzp-team")
        team.select_option("BOS")
        expect(results).to_have_count(1)
        results.first.tap()
        expect(profile).to_have_attribute("data-player-key", PLAYER_ID)
        expect(profile.get_by_role("heading", name=ATHLETE)).to_be_visible()
        back.tap()
        expect(team).to_have_value("BOS")
        expect(search).to_have_value("a")
        assert page.evaluate("window.fixtureRequests.filter(e => e?.type === 'premium_player_catalog').length") == catalog_events
        assert page.evaluate("!window.fixtureRequests.some(e => e?.type === 'search')")
        assert not errors, errors
    finally:
        context.close()


def check_missing_attempts(browser, url):
    context, page, frame, errors = open_app(browser, url, (390, 844), "premium")
    athlete = "Ivana Test-Smith"
    try:
        nav_players(frame)
        frame.get_by_role("button", name=f"Pokaż profil zawodnika: {athlete}").tap()
        attempts = frame.locator('[data-hzp-market="FG3A"]')
        expect(attempts.locator("strong")).to_have_text("—")
        expect(attempts).to_have_accessible_description(
            "Brak tej statystyki · potwierdzone występy: 0/12 · dane testowe"
        )
        minutes = frame.locator('[data-hzp-market="MIN"]')
        expect(minutes.locator("strong")).to_have_text("31,5")
        expect(minutes).to_have_accessible_description(
            re.compile(r"^Potwierdzone występy: 12/12 .* dane testowe$")
        )
        attempts.tap()
        frame.locator("#hzp-props-dialog").get_by_role("button", name="Przejdź do Player Props").tap()
        expect(frame.locator("#query")).to_have_value(athlete)
        expect(frame.locator("#market")).to_have_value("FG3A")
        frame.locator("#line").fill("3")
        frame.locator('[data-side="OVER"]').tap()
        frame.locator("#search-btn").tap()
        expect(frame.locator("#notice")).to_contain_text("Brak pełnej zweryfikowanej historii sezonu")
        expect(frame.locator("#chart-svg .bb-plot-bar")).to_have_count(0)
        search = page.evaluate("window.fixtureRequests.filter(event => event?.type === 'search').at(-1)")
        assert search["player_id"] == "90000002"
        assert not errors, errors
    finally:
        context.close()


def check_role_change(browser, url):
    context, _, frame, _ = open_app(browser, url, (1231, 691), "admin")
    try:
        nav_players(frame)
        expect(frame.locator(".hzp-player-row")).to_have_count(7)
        frame.wait_for_function("window.fixturePayload?.premium_player_averages?.attempted_ids?.length === 7")
        dialog = frame.locator("#hzp-props-dialog")
        tile = frame.locator('[data-hzp-market="PTS"]')
        frame.locator("#hzp-search").fill(ATHLETE)
        tile.click()
        expect(dialog).to_be_visible()
        epoch = frame.evaluate("window.fixturePayload.auth.session_epoch")
        send(frame, "fixture_role", role="admin", account="alternate")
        frame.wait_for_function("(epoch) => window.fixturePayload?.auth?.session_epoch > epoch", arg=epoch)
        expect(dialog).to_be_hidden()
        expect(frame.locator("#hzp-search")).to_have_value("")
        expect(frame.locator(".hzp-player-row")).to_have_count(7)
        # Let the new account's real history request finish before sending another
        # fixture command on the same Streamlit component value channel.
        expect(frame.locator('[data-hzp-market="MIN"] strong')).to_have_text("31,5")
        tile.click()
        expect(dialog).to_be_visible()
        send(frame, "fixture_role", role="free")
        frame.wait_for_function("window.fixturePayload?.auth?.role === 'free'")
        expect(frame.locator("#hzp-props-dialog")).to_be_hidden()
        expect(frame.locator("#hzp-players-pane")).to_be_hidden()
        expect(frame.locator(".hzp-player-row")).to_have_count(0)
        assert frame.evaluate("window.fixturePayload.premium_player_catalog === null")
        assert frame.evaluate("window.fixturePayload.premium_player_averages === null")

        paywall = frame.locator("#hz-paywall-dialog")
        expect(paywall).to_be_visible()
        send(frame, "fixture_role", role="premium")
        frame.wait_for_function("window.fixturePayload?.auth?.role === 'premium'")
        expect(paywall).to_be_hidden()
        assert frame.evaluate("window.fixturePayload.premium_player_catalog === null")
        nav_players(frame)
        expect(frame.locator("#hzp-players-pane")).to_be_visible()
        expect(frame.locator('[data-hzp-market="MIN"] strong')).to_have_text("31,5")
        expect(dialog).to_be_hidden()
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--output", type=Path, default=Path("test-results/v12-players"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with fixture_server(args.output) as url, sync_playwright() as pw:
        browser = getattr(pw, args.browser).launch()
        check_access(browser, url)
        check_catalog_request_recovery(browser, url)
        check_history_request_recovery(browser, url)
        for viewport in DESKTOP + MOBILE:
            check_player_view(browser, url, viewport, args.output)
            print(f"{args.browser}: {viewport[0]}x{viewport[1]} passed", flush=True)
        check_player_view(browser, url, DESKTOP[0], args.output, role="admin")
        check_all_market_redirects(browser, url)
        check_edit_after_redirect(browser, url)
        check_rotation(browser, url, args.output)
        check_mobile_spotlight_navigation(browser, url)
        check_missing_attempts(browser, url)
        check_role_change(browser, url)
        browser.close()
    print(f"{args.browser}: Spotlight, 3PA/MIN, authorisation and session transition passed.")


if __name__ == "__main__":
    main()
