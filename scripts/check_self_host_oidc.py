"""Verify real Streamlit OIDC, roles and read-only Tracker via staging."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


FRAME = '[data-testid="stMain"] iframe'
OBSERVE = """
window.addEventListener("message", event => {
  const data = event.data;
  if (data?.type === "streamlit:render") window.fixturePayload = data.args?.payload;
});
"""


def new_context(browser, url):
    origins = {urlsplit(url).netloc, "127.0.0.1:8403"}
    # The surrounding Compose smoke verifies the TLS chain. Chromium's
    # separate trust store does not contain the private staging root.
    context = browser.new_context(ignore_https_errors=True, viewport={"width": 1231, "height": 780})
    context.route("**/*", lambda route:
                  route.continue_() if urlsplit(route.request.url).netloc in origins else route.abort())
    context.add_init_script(OBSERVE)
    page = context.new_page()
    websockets = []
    page.on("websocket", lambda socket: websockets.append(socket))
    page.goto(url, wait_until="domcontentloaded")
    return context, page, websockets


def account(page, role, tracker_status=None):
    iframe = page.locator(FRAME).first
    expect(iframe).to_be_visible(timeout=30000)
    frame = iframe.element_handle().content_frame()
    frame.wait_for_function("role => window.fixturePayload?.auth?.role === role", arg=role, timeout=30000)
    tracker = frame.evaluate("window.fixturePayload.premium_simulation?.tracker_snapshot")
    if tracker_status:
        assert tracker and tracker["status"] == tracker_status, tracker
        assert tracker["models"]["legacy_v72"]["games"] == 1
        assert tracker["models"]["legacy_v72"]["winner_accuracy_pct"] == 100
    else:
        assert tracker is None
    frame.locator('aside [data-page="settings"]').click()
    expect(frame.locator("#hz-account")).to_have_attribute("data-role", role)
    return frame


def login(page, frame, url, name):
    frame.locator("#hz-account-login").click()
    page.wait_for_url("http://127.0.0.1:8403/authorize**")
    button = page.get_by_role("button", name=name)
    expect(button).to_be_visible()
    with page.expect_response(lambda response: urlsplit(response.url).path == "/oauth2callback") as response:
        button.click()
    assert response.value.status in (302, 303)
    page.wait_for_url(url)


def logout(page, frame, url):
    with page.expect_response(lambda response: urlsplit(response.url).path == "/auth/logout"):
        frame.locator("#hz-account-logout").click()
    page.wait_for_url(url)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="https://localhost:8443/")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    url = args.url.rstrip("/") + "/"
    if urlsplit(url).hostname not in {"localhost", "127.0.0.1"}:
        parser.error("Use the loopback self-host test service")
    args.output.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context, page, sockets = new_context(browser, url)
        guest_context, guest_page, _ = new_context(browser, url)
        try:
            frame = account(page, "guest")
            login(page, frame, url, "Staging Free")
            frame = account(page, "free")
            expect(frame.locator("#hza-summary-profile")).to_have_text("Staging Free")
            page.screenshot(path=args.output / "oidc-free.png")
            logout(page, frame, url)

            frame = account(page, "guest")
            login(page, frame, url, "Staging Admin")
            frame = account(page, "admin", "ready")
            expect(frame.locator("#hza-summary-profile")).to_have_text("Staging Admin")
            expect(frame.locator("#hza-access")).to_have_text("Administrator")
            page.screenshot(path=args.output / "oidc-admin.png")
            page.reload(wait_until="domcontentloaded")
            frame = account(page, "admin", "ready")
            account(guest_page, "guest")
            assert any(urlsplit(ws.url).path == "/_stcore/stream" and not ws.is_closed()
                       and urlsplit(ws.url).scheme == ("wss" if urlsplit(url).scheme == "https" else "ws")
                       for ws in sockets), "The signed-in session requires an active WebSocket"
            logout(page, frame, url)
            account(page, "guest")
        finally:
            guest_context.close()
            context.close()
            browser.close()
    (args.output / "oidc-session.json").write_text(json.dumps({
        "roles": ["guest", "free", "guest", "admin", "admin after reload", "guest"],
        "independent_guest": True,
        "tracker": {"admin_sample": 1, "guest_hidden": True, "free_hidden": True},
        "transport": urlsplit(url).scheme,
    }, indent=2) + "\n")
    print("Streamlit OIDC callbacks, account changes and read-only Tracker passed.")


if __name__ == "__main__":
    main()
