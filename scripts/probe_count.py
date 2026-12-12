from __future__ import annotations

from playwright.sync_api import sync_playwright

from src.scraper import _dismiss_overlays

URL = "https://www.carbravo.com/shopping/inventory/search?radius=250&sort=distance%2CASC&zipCode=64101"


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False, channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.goto(URL, wait_until="domcontentloaded", timeout=90000)
        _dismiss_overlays(page)
        page.wait_for_timeout(8000)
        info = page.evaluate(
            """() => {
              const match = document.body.innerText.match(/([\\d,]+)\\s*vehicle/i);
              return {
                count: match ? match[1] : null,
                cards: document.querySelectorAll('[id^="vehicle-card-"]').length,
              };
            }"""
        )
        print(info)
        browser.close()


if __name__ == "__main__":
    main()
