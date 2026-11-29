"""Verify the fixed bottom navigation through the real Streamlit iframe."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from v12_mobile_qa import MOBILE


def smoke(browser, url, size, output):
    width, height = size
    with browser.new_context(viewport={"width": width, "height": height},
                             has_touch=True, is_mobile=True) as context:
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded")
        frame = page.frame_locator('[data-testid="stMain"] iframe').first
        nav = frame.locator("#hz-mobile-nav")
        expect(nav).to_be_visible(timeout=45000)
        iframe = page.locator('[data-testid="stMain"] iframe').first
        bounds = nav.bounding_box()
        assert abs(bounds["y"] + bounds["height"] - height) <= 2, (size, bounds)
        assert iframe.evaluate("""el => document.elementFromPoint(
            innerWidth/2, innerHeight-10) === el"""), size
        page.screenshot(path=output / f"streamlit-home-{width}x{height}.png")
        nav.locator("[data-page=props]").tap()
        expect(frame.locator("#hero")).to_be_visible()
        frame.locator("#query").evaluate("el => el.ownerDocument.defaultView.scrollTo(0,10000)")
        box = frame.locator("#take").bounding_box()
        assert 0 <= box["y"] < height, (size, box)
        page.screenshot(path=output / f"streamlit-props-bottom-{width}x{height}.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", choices=("chromium", "webkit"), required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = getattr(p, args.browser).launch()
        for size in MOBILE:
            smoke(browser, args.url, size, args.output)
        browser.close()
    print(f"{args.browser}: {len(MOBILE)} Streamlit iframe viewports passed")


if __name__ == "__main__":
    main()
