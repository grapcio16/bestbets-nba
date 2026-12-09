"""Verify the fixed bottom navigation through the real Streamlit iframe."""

import argparse
from pathlib import Path
import re

from playwright.sync_api import expect, sync_playwright

from v12_mobile_qa import MOBILE

HOST_SHELF = 60


def wait_for_bottom_navigation(page, iframe, height):
    # Streamlit can briefly show an execution placeholder above the iframe.
    # Wait for the frame and its bottom edge to reach their final position.
    page.wait_for_function("""([frame, height]) => {
        const nav = frame.contentDocument?.getElementById("hz-mobile-nav");
        if (!nav || !nav.getClientRects().length) return false;
        return Math.abs(frame.getBoundingClientRect().top + nav.getBoundingClientRect().bottom - height) <= 2;
    }""", arg=[iframe.element_handle(), height - HOST_SHELF], timeout=10000)


def check_breakpoint_transition(page, frame, iframe, nav, height, output):
    shell = frame.locator("#app-shell")
    page.set_viewport_size({"width": 769, "height": height})
    expect(shell).to_have_class(re.compile(r"\bhz-independent-scroll\b"))
    expect(nav).to_be_hidden()
    expect(frame.locator("aside").first).to_be_visible()
    expect(frame.locator("#hero")).to_be_visible()
    page.screenshot(path=output / f"streamlit-props-resize-769x{height}.png")

    page.set_viewport_size({"width": 768, "height": height})
    expect(shell).to_have_class(re.compile(r"\bhz-mobile-layout\b"))
    expect(nav).to_be_visible()
    expect(frame.locator("aside").first).to_be_hidden()
    expect(frame.locator("#hero")).to_be_visible()
    wait_for_bottom_navigation(page, iframe, height)
    assert shell.evaluate("node => node.ownerDocument.documentElement.scrollWidth === 768")
    nav.locator("[data-page=home]").tap()
    expect(frame.locator("#bestbets-centre")).to_be_visible()


def check_guest_navigation(page, frame, iframe, nav, size, output):
    width, height = size
    for key, panel in (("games", "#schedule-pane"), ("simulations", "#simulations-pane")):
        nav.locator(f"[data-page={key}]").tap()
        expect(nav.locator(f"[data-page={key}]")).to_have_attribute("aria-current", "page")
        expect(frame.locator(panel)).to_be_visible()
        wait_for_bottom_navigation(page, iframe, height)

    more = nav.locator("#hz-mobile-more-trigger")
    menu = frame.locator("#hz-mobile-more-panel")
    more.tap()
    expect(more).to_have_attribute("aria-expanded", "true")
    menu.locator("[data-page=settings]").tap()
    expect(menu).to_be_hidden()
    expect(frame.locator("#hz-account-role")).to_have_text("GOŚĆ")

    shell = frame.locator("#app-shell")
    shell.evaluate("node => node.scrollTop = node.scrollHeight")
    support = frame.locator(".hza-support")
    expect(support).to_be_in_viewport()
    assert shell.evaluate("node => node.scrollTop > 0")
    assert shell.evaluate("node => node.ownerDocument.documentElement.scrollWidth === innerWidth")
    wait_for_bottom_navigation(page, iframe, height)
    page.screenshot(path=output / f"streamlit-settings-bottom-{width}x{height}.png")
    nav.locator("[data-page=home]").tap()
    expect(frame.locator("#bestbets-centre")).to_be_visible()
    assert shell.evaluate("node => node.scrollTop === 0")


def smoke(browser, url, size, output):
    width, height = size
    with browser.new_context(viewport={"width": width, "height": height},
                             has_touch=True, is_mobile=True) as context:
        context.route("**/*", lambda route: (
            route.continue_() if route.request.url.startswith(url.rstrip("/") + "/") else route.abort()
        ))
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded")
        frame = page.frame_locator('[data-testid="stMain"] iframe').first
        nav = frame.locator("#hz-mobile-nav")
        expect(nav).to_be_visible(timeout=45000)
        iframe = page.locator('[data-testid="stMain"] iframe').first
        wait_for_bottom_navigation(page, iframe, height)
        assert iframe.evaluate("""(el, shelf) => document.elementFromPoint(
            innerWidth/2, innerHeight-shelf-10) === el""", HOST_SHELF), size
        # Simulate provider-owned controls in the reserved shelf; do not hide them.
        page.evaluate("""() => {
            const badge = document.createElement('div');
            badge.id = 'qa-cloud-badge';
            badge.style.cssText = 'position:fixed;right:0;bottom:0;width:120px;height:52px;z-index:999999;background:#f44';
            badge.textContent = 'Hosting controls';
            document.body.appendChild(badge);
        }""")
        assert iframe.evaluate("""el => el.getBoundingClientRect().bottom <=
            document.querySelector('#qa-cloud-badge').getBoundingClientRect().top"""), size
        shell = frame.locator("#app-shell")
        assert shell.evaluate("node => node.scrollHeight > node.clientHeight"), size
        # Playwright supports real wheel input on Chromium mobile, but its
        # mobile WebKit protocol explicitly rejects Mouse.wheel. Check actual
        # scroll geometry there and keep physical touch swipe as a device gate.
        if browser.browser_type.name == "webkit":
            shell.evaluate("node => node.scrollBy(0, 650)")
            print(f"WebKit {width}x{height}: programmatic scroll; physical swipe pending")
        else:
            box = iframe.bounding_box()
            page.mouse.move(box["x"] + width / 2, box["y"] + box["height"] / 2)
            page.mouse.wheel(0, 650)
        page.wait_for_function("""el => el.contentDocument.querySelector('#app-shell').scrollTop > 0""",
                               arg=iframe.element_handle(), timeout=5000)
        nav.locator("#hz-mobile-more-trigger").tap()
        expect(frame.locator("#hz-mobile-more-panel")).to_be_visible()
        nav.locator("#hz-mobile-more-trigger").tap()
        expect(frame.locator("#hz-mobile-more-panel")).to_be_hidden()
        nav.locator("[data-page=home]").tap()
        assert shell.evaluate("node => node.scrollTop === 0"), size
        page.evaluate("document.getElementById('qa-cloud-badge').remove()")
        page.screenshot(path=output / f"streamlit-home-{width}x{height}.png")
        nav.locator("[data-page=props]").tap()
        expect(frame.locator("#hero")).to_be_visible()
        frame.locator("#app-shell").evaluate("node => node.scrollTop = node.scrollHeight")
        box = frame.locator("#take").bounding_box()
        assert 0 <= box["y"] < height, (size, box)
        page.screenshot(path=output / f"streamlit-props-bottom-{width}x{height}.png")
        if width == 768:
            check_breakpoint_transition(page, frame, iframe, nav, height, output)
        if size in ((390, 844), (844, 390)):
            check_guest_navigation(page, frame, iframe, nav, size, output)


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
