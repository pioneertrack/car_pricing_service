from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout, sync_playwright

logger = logging.getLogger(__name__)

VIN_RE = re.compile(r"\b([A-HJ-NPR-Z0-9]{17})\b")
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
PRICE_RE = re.compile(r"\$\s*([\d,]+(?:\.\d{2})?)")
MILEAGE_RE = re.compile(r"([\d,]+)\s*(?:miles|mi)\b", re.I)
DISTANCE_RE = re.compile(r"([\d,]+(?:\.\d+)?)\s*(?:mi|miles)\s*(?:away)?", re.I)
CITY_ST_RE = re.compile(r"([A-Za-z .'-]+,\s*[A-Z]{2})(?:\s+\d{5})?")
STATUS_WORDS = (
    "low mileage",
    "bravo",
    "budget",
    "certified",
    "great deal",
    "good deal",
    "fair deal",
    "one owner",
    "accident free",
    "carfax",
)

DETAIL_HREF_RE = re.compile(
    r"/shopping/inventory/(?:details|vehicle|vdp)[^\"'\s]*",
    re.I,
)


@dataclass
class Listing:
    vin: str
    year: int | None = None
    make: str | None = None
    model: str | None = None
    series: str | None = None
    brand: str | None = None
    category: str | None = None
    price: float | None = None
    mileage: int | None = None
    distance_miles: float | None = None
    address: str | None = None
    dealer_name: str | None = None
    status: str | None = None
    url: str | None = None
    title: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_row(self) -> dict[str, Any]:
        data = asdict(self)
        extra = data.pop("extra")
        data["extra_json"] = extra
        return data


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _first_vin(*parts: str | None) -> str | None:
    for part in parts:
        if not part:
            continue
        match = VIN_RE.search(part.upper())
        if match:
            return match.group(1)
    return None


def _vin_from_url(url: str) -> str | None:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    for key in ("vinSlug", "vin", "vehicleVin", "vinNumber"):
        values = query.get(key) or []
        if values:
            vin = _first_vin(values[0]) or values[0].split("-")[-1].upper()
            if VIN_RE.fullmatch(vin):
                return vin
    for segment in reversed(parsed.path.split("/")):
        vin = _first_vin(segment)
        if vin:
            return vin
    return _first_vin(url)


def _parse_price(text: str) -> float | None:
    match = PRICE_RE.search(text)
    if not match:
        return None
    return float(match.group(1).replace(",", ""))


def _parse_mileage_and_distance(text: str) -> tuple[int | None, float | None]:
    mileage = None
    distance = None
    miles_hits = list(MILEAGE_RE.finditer(text))
    for match in miles_hits:
        value = float(match.group(1).replace(",", ""))
        snippet = text[max(0, match.start() - 12) : match.end() + 12].lower()
        if "away" in snippet or value < 400:
            if distance is None:
                distance = value
        elif mileage is None:
            mileage = int(value)
    if mileage is None and miles_hits:
        biggest = max(float(m.group(1).replace(",", "")) for m in miles_hits)
        if biggest >= 400:
            mileage = int(biggest)
    return mileage, distance


def _parse_year_make_model(lines: list[str]) -> tuple[int | None, str | None, str | None, str | None]:
    for line in lines:
        match = YEAR_RE.search(line)
        if not match:
            continue
        year = int(match.group(1))
        rest = _clean(line[match.end() :])
        if not rest:
            continue
        parts = rest.split(" ", 2)
        make = parts[0] if parts else None
        model = None
        series = None
        if len(parts) >= 2:
            model = parts[1]
        if len(parts) == 3:
            series = parts[2]
        return year, make, model, series
    return None, None, None, None


def _status_from_text(text: str) -> str | None:
    found: list[str] = []
    lower = text.lower()
    for word in STATUS_WORDS:
        if word in lower and word.title() not in found:
            found.append(word.title() if word != "bravo" else "Bravo")
    return ", ".join(dict.fromkeys(found)) or None


def _extract_from_card(card_text: str, href: str | None, page_url: str) -> Listing | None:
    text = _clean(card_text)
    url = urljoin(page_url, href) if href else None
    vin = _vin_from_url(url or "") or _first_vin(text)
    if not vin:
        return None

    lines = [ln.strip() for ln in card_text.splitlines() if ln.strip()]
    year, make, model, series = _parse_year_make_model(lines)
    mileage, distance = _parse_mileage_and_distance(text)
    price = _parse_price(text)
    city = CITY_ST_RE.search(text)
    title_parts = [str(p) for p in (year, make, model, series) if p]
    title = " ".join(title_parts) if title_parts else (lines[0] if lines else vin)

    extra_lines = [
        ln
        for ln in lines
        if not YEAR_RE.search(ln)
        and not PRICE_RE.search(ln)
        and "mile" not in ln.lower()
        and not CITY_ST_RE.search(ln)
    ]
    dealer = extra_lines[-1] if extra_lines and len(extra_lines[-1]) > 3 else None

    return Listing(
        vin=vin,
        year=year,
        make=make,
        model=model,
        series=series,
        brand=make,
        category=None,
        price=price,
        mileage=mileage,
        distance_miles=distance,
        address=city.group(1) if city else None,
        dealer_name=dealer,
        status=_status_from_text(text),
        url=url,
        title=title,
        extra={"raw_text": text[:500]},
    )


def _dismiss_overlays(page: Page) -> None:
    candidates = [
        "button:has-text('Accept')",
        "button:has-text('Accept All')",
        "button:has-text('I Agree')",
        "button:has-text('Got it')",
        "button:has-text('Close')",
        "[aria-label='Close']",
    ]
    for selector in candidates:
        try:
            loc = page.locator(selector).first
            if loc.is_visible(timeout=800):
                loc.click(timeout=800)
        except Exception:
            continue


def _card_locator(page: Page):
    selectors = [
        "[id^='vehicle-card-']",
        "[class*='vehicleList_vehicleTile']",
        "a[href*='vinSlug']",
        "a[href*='/shopping/inventory/details']",
        "a[href*='/shopping/inventory/vehicle']",
    ]
    for selector in selectors:
        loc = page.locator(selector)
        if loc.count() > 0:
            return loc
    return page.locator("[class*='vehicleTile']")


def _card_href(card) -> str | None:
    try:
        href = card.get_attribute("href")
        if href:
            return href
    except Exception:
        pass
    try:
        link = card.locator("a[href*='inventory']").first
        if link.count():
            return link.get_attribute("href")
    except Exception:
        pass
    html = card.inner_html()
    match = DETAIL_HREF_RE.search(html)
    return match.group(0) if match else None


def _try_load_more(page: Page) -> bool:
    labels = ["Load more", "Show more", "See more", "Next"]
    for label in labels:
        button = page.get_by_role("button", name=re.compile(label, re.I))
        try:
            if button.count() and button.first.is_enabled() and button.first.is_visible():
                button.first.click()
                page.wait_for_timeout(1500)
                return True
        except Exception:
            continue
    return False


def _reported_total(page: Page) -> int | None:
    match = re.search(r"([\d,]+)\s*vehicle", page.inner_text("body"), re.I)
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def _scroll_to_bottom(page: Page) -> None:
    page.evaluate(
        """() => {
          window.scrollTo(0, document.documentElement.scrollHeight);
          const cards = document.querySelectorAll('[id^="vehicle-card-"]');
          if (cards.length) cards[cards.length - 1].scrollIntoView({block: 'end'});
        }"""
    )
    page.mouse.wheel(0, 3000)


def _dump_cards(page: Page) -> list[dict[str, str]]:
    return page.evaluate(
        """() => {
          const nodes = [...document.querySelectorAll('[id^="vehicle-card-"]')];
          const fallback = nodes.length
            ? nodes
            : [...document.querySelectorAll('[class*="vehicleList_vehicleTile"]')];
          return fallback.map((el) => {
            const link = el.closest('a') || el.querySelector('a[href*="inventory"]');
            return {
              id: el.id || '',
              href: (link && link.href) || '',
              text: el.innerText || '',
            };
          });
        }"""
    )


def scrape_listings(search_url: str, headless: bool = True, max_listings: int = 400) -> list[Listing]:
    found: dict[str, Listing] = {}
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(headless=headless, channel="chrome")
        except Exception:
            browser = playwright.chromium.launch(headless=headless)
        context = browser.new_context(
            viewport={"width": 1440, "height": 1100},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()
        logger.info("Opening search page")
        page.goto(search_url, wait_until="domcontentloaded", timeout=90000)
        _dismiss_overlays(page)
        try:
            page.wait_for_selector("[id^='vehicle-card-']", timeout=45000)
        except PlaywrightTimeout:
            logger.warning("Timed out waiting for vehicle tiles")

        page.wait_for_timeout(2500)
        target = _reported_total(page)
        if target:
            logger.info("Site reports %s vehicles", target)

        stagnant = 0
        while len(found) < max_listings and stagnant < 6:
            before = len(found)
            for card in _dump_cards(page):
                listing = _extract_from_card(card.get("text", ""), card.get("href"), search_url)
                if listing:
                    found[listing.vin] = listing
            if target and len(found) >= min(target, max_listings):
                logger.info("Collected all reported listings (%s)", len(found))
                break
            if len(found) > before:
                stagnant = 0
                logger.info("Collected %s listings so far", len(found))
            else:
                stagnant += 1
            _try_load_more(page)
            previous_dom = page.locator("[id^='vehicle-card-']").count()
            _scroll_to_bottom(page)
            try:
                page.wait_for_function(
                    "previous => document.querySelectorAll('[id^=\"vehicle-card-\"]').length > previous",
                    arg=previous_dom,
                    timeout=8000,
                )
            except PlaywrightTimeout:
                page.wait_for_timeout(1500)

        browser.close()

    listings = list(found.values())
    logger.info("Scrape finished with %s unique VINs", len(listings))
    return listings
