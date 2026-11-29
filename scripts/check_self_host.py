"""Smoke and baseline timing through the deployed HTTPS reverse proxy."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import ssl
from time import perf_counter
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def http_timings(url, tls, samples, workers):
    def request(_):
        start = perf_counter()
        with urlopen(url, context=tls, timeout=10) as response:
            if response.status != 200:
                raise RuntimeError(f"Expected HTTP 200, got {response.status}")
            response.read()
        return (perf_counter() - start) * 1000

    with ThreadPoolExecutor(max_workers=workers) as pool:
        times = sorted(pool.map(request, range(samples)))
    return {
        "samples": len(times),
        "p50_ms": round(times[math.ceil(len(times) * 0.50) - 1], 2),
        "p95_ms": round(times[math.ceil(len(times) * 0.95) - 1], 2),
        "max_ms": round(times[-1], 2),
    }


def browser_timings(url, concurrency, screenshot):
    contexts, sessions = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for _ in range(concurrency):
            # The HTTPS endpoint was already verified against the supplied
            # root CA. Chromium has a separate test-runner trust store.
            context = browser.new_context(ignore_https_errors=True)
            contexts.append(context)
            page = context.new_page()
            sockets = []
            page.on("websocket", lambda socket, dest=sockets: dest.append(socket))
            sessions.append((page, sockets, perf_counter()))
            page.goto(url, wait_until="domcontentloaded")
        durations = []
        for page, sockets, start in sessions:
            frame = page.frame_locator('[data-testid="stMain"] iframe').first
            expect(frame.locator("#bc-day-label, #hz-mobile-day-label").first).to_be_attached(timeout=45000)
            expect(frame.locator("aside [data-page='settings']")).to_be_visible(timeout=45000)
            websocket = next((ws for ws in sockets if urlparse(ws.url).path == "/_stcore/stream"), None)
            assert websocket and websocket.url.startswith("wss://") and not websocket.is_closed()
            frame.locator("aside [data-page='settings']").click()
            expect(frame.locator("#hz-account")).to_be_visible()
            durations.append(round((perf_counter() - start) * 1000, 2))
        if screenshot:
            sessions[0][0].screenshot(path=screenshot)
        for context in contexts:
            context.close()
        browser.close()
    return {"websocket_sessions": concurrency, "settings_ready_ms": durations}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="https://localhost:8443")
    parser.add_argument("--ca", help="PEM file for a private staging CA")
    parser.add_argument("--samples", type=int, default=40)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--browser-sessions", type=int, default=3)
    parser.add_argument("--screenshot")
    args = parser.parse_args()
    url = args.url.rstrip("/")
    if urlparse(url).scheme != "https" or min(args.samples, args.workers, args.browser_sessions) < 1:
        parser.error("Use an HTTPS URL and positive sample and concurrency counts")
    tls = ssl.create_default_context(cafile=args.ca)
    print(json.dumps({
        "health": http_timings(url + "/_stcore/health", tls, args.samples, args.workers),
        "shell": http_timings(url + "/", tls, args.samples, args.workers),
        "browser": browser_timings(url, args.browser_sessions, args.screenshot),
    }, indent=2))


if __name__ == "__main__":
    main()
