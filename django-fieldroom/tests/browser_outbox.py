"""Run the offline queue checks in a disposable, secure Chromium origin."""

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    try:
        page = browser.new_page()
        page.route("**/*", lambda route: route.fulfill(body="<html></html>", content_type="text/html"))
        page.goto("https://localhost/")
        for script in ("src/fieldroom/static/fieldroom/outbox.js", "tests/outbox.js"):
            page.add_script_tag(path=ROOT / script)
        page.evaluate("testOutbox()")
    finally:
        browser.close()
