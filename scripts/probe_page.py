from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import load_settings  # noqa: E402
from src.scraper import _card_href, _card_locator, _dismiss_overlays  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402


def main() -> None:
    settings = load_settings()
    out_dir = ROOT / "data"
    out_dir.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.goto(settings.search_url, wait_until="domcontentloaded", timeout=90000)
        _dismiss_overlays(page)
        page.wait_for_timeout(8000)
        cards = _card_locator(page)
        print(f"Cards found: {cards.count()}")
        sample = []
        for i in range(min(3, cards.count())):
            card = cards.nth(i)
            text = card.inner_text()
            href = _card_href(card)
            sample.append(f"--- card {i} href={href}\n{text}\n")
        (out_dir / "probe_cards.txt").write_text("\n".join(sample), encoding="utf-8")
        page.screenshot(path=str(out_dir / "probe.png"), full_page=True)
        print(f"Wrote {out_dir / 'probe_cards.txt'} and {out_dir / 'probe.png'}")
        input("Press Enter to close the browser...")
        browser.close()


if __name__ == "__main__":
    main()
