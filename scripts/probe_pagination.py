from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from src.config import load_settings
from src.scraper import _card_locator, _dismiss_overlays


def main() -> None:
    settings = load_settings()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False, channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.goto(settings.search_url, wait_until="domcontentloaded", timeout=90000)
        _dismiss_overlays(page)
        page.wait_for_timeout(6000)

        info = page.evaluate(
            """() => {
              const text = document.body.innerText;
              const countMatch = text.match(/([\\d,]+)\\s*vehicle/i);
              const buttons = [...document.querySelectorAll('button, a, [role="button"]')]
                .map(el => (el.innerText || '').trim())
                .filter(t => t && t.length < 40)
                .slice(0, 40);
              const list = document.querySelector('[class*="vehicleList_vehicleListWrapper"]')
                || document.querySelector('[class*="vehicleList"]');
              const scrollables = [...document.querySelectorAll('*')].filter(el => {
                const s = getComputedStyle(el);
                return (s.overflowY === 'auto' || s.overflowY === 'scroll') && el.scrollHeight > el.clientHeight + 40;
              }).map(el => ({
                tag: el.tagName,
                className: String(el.className).slice(0, 80),
                scrollHeight: el.scrollHeight,
                clientHeight: el.clientHeight,
              })).slice(0, 8);
              return {
                countText: countMatch ? countMatch[0] : null,
                cardIds: document.querySelectorAll('[id^="vehicle-card-"]').length,
                tiles: document.querySelectorAll('[class*="vehicleList_vehicleTile"]').length,
                listScroll: list ? {scrollHeight: list.scrollHeight, clientHeight: list.clientHeight} : null,
                docHeight: document.documentElement.scrollHeight,
                buttons,
                scrollables,
              };
            }"""
        )
        print("INITIAL", info)
        cards = _card_locator(page)
        print("locator count", cards.count())

        for step in range(8):
            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
            page.mouse.wheel(0, 4000)
            page.wait_for_timeout(2500)
            after = page.evaluate(
                """() => ({
                  cardIds: document.querySelectorAll('[id^="vehicle-card-"]').length,
                  tiles: document.querySelectorAll('[class*="vehicleList_vehicleTile"]').length,
                  docHeight: document.documentElement.scrollHeight,
                  y: window.scrollY,
                })"""
            )
            print(f"scroll {step}", after)

        browser.close()


if __name__ == "__main__":
    main()
