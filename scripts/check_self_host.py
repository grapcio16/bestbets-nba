"""Smoke and baseline timing through the deployed HTTPS reverse proxy."""

import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import math
import ssl
from time import perf_counter
from urllib.parse import urlparse
from urllib.request import urlopen

from playwright.async_api import async_playwright, expect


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


async def browser_timings(url, concurrency, screenshot):
    async def session(page):
        async with page.expect_websocket(
            predicate=lambda socket: urlparse(socket.url).path == "/_stcore/stream",
            timeout=45000,
        ) as connection:
            start = perf_counter()
            await page.goto(url, wait_until="domcontentloaded")
            frame = page.frame_locator('[data-testid="stMain"] iframe').first
            await expect(frame.locator("#bc-day-label, #hz-mobile-day-label").first).to_be_attached(timeout=45000)
            settings = frame.locator("aside [data-page='settings']")
            await expect(settings).to_be_visible(timeout=45000)
            iframe_ready = round((perf_counter() - start) * 1000, 2)
        websocket = await connection.value
        await settings.click()
        await expect(frame.locator("#hz-account")).to_be_visible()
        return websocket, iframe_ready, round((perf_counter() - start) * 1000, 2)

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            # Each session has its own cookie jar. The caller verifies the
            # supplied TLS CA before using the browser's separate trust store.
            contexts = await asyncio.gather(*(
                browser.new_context(ignore_https_errors=True) for _ in range(concurrency)
            ))
            pages = await asyncio.gather(*(context.new_page() for context in contexts))
            results = await asyncio.gather(*(session(page) for page in pages))
            for socket, _, _ in results:
                assert socket.url.startswith("wss://") and not socket.is_closed()
            if screenshot:
                await pages[0].screenshot(path=screenshot)
        finally:
            await browser.close()
    return {
        "websocket_sessions": len(results),
        "iframe_ready_ms": [iframe for _, iframe, _ in results],
        "settings_ready_ms": [settings for _, _, settings in results],
    }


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
        "browser": asyncio.run(browser_timings(url, args.browser_sessions, args.screenshot)),
    }, indent=2))


if __name__ == "__main__":
    main()
