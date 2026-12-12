from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

from src.scraper import PRICE_RE, _dismiss_overlays, _extract_from_card

SEARCH = (
    "https://www.carbravo.com/shopping/inventory/search"
    "?radius=250&sort=distance%2CASC&zipCode=64101"
)
CHEAPEST = (
    "https://www.carbravo.com/shopping/inventory/search"
    "?radius=250&sort=price%2CASC&zipCode=64101"
)


def _count(page) -> int | None:
    text = page.locator("body").inner_text()
    match = re.search(r"([\d,]+)\s*vehicle", text, re.I)
    return int(match.group(1).replace(",", "")) if match else None


def _dump(page) -> list[dict]:
    return page.evaluate(
        """() => {
          const nodes = [...document.querySelectorAll('[id^="vehicle-card-"]')];
          return nodes.map((el) => {
            const link = el.closest('a') || el.querySelector('a[href*="inventory"]');
            return { href: (link && link.href) || '', text: el.innerText || '' };
          });
        }"""
    )


def main() -> None:
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=False, channel="chrome")
        except Exception:
            browser = playwright.chromium.launch(headless=False)
        page = browser.new_page(viewport={"width": 1440, "height": 1100})

        page.goto(SEARCH, wait_until="domcontentloaded", timeout=90000)
        _dismiss_overlays(page)
        page.wait_for_selector("[id^='vehicle-card-']", timeout=45000)
        page.wait_for_timeout(3000)
        count = _count(page)

        page.goto(CHEAPEST, wait_until="domcontentloaded", timeout=90000)
        _dismiss_overlays(page)
        page.wait_for_selector("[id^='vehicle-card-']", timeout=45000)
        page.wait_for_timeout(3000)

        cheapest = None
        for card in _dump(page):
            listing = _extract_from_card(card.get("text", ""), card.get("href"), CHEAPEST)
            prices = [float(m.replace(",", "")) for m in PRICE_RE.findall(card.get("text", ""))]
            price = listing.price if listing and listing.price is not None else (min(prices) if prices else None)
            if price is None:
                continue
            if cheapest is None or price < cheapest["price"]:
                cheapest = {
                    "price": price,
                    "title": listing.title if listing else card.get("text", "")[:80],
                    "vin": listing.vin if listing else "",
                }
        browser.close()

        out = ROOT / "data" / "live_stats.txt"
        lines = [
            f"count={count}",
            f"cheapest_price={None if cheapest is None else cheapest['price']}",
            f"cheapest_title={None if cheapest is None else cheapest['title']}",
            f"cheapest_vin={None if cheapest is None else cheapest['vin']}",
        ]
        out.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))


if __name__ == "__main__":
    main()
