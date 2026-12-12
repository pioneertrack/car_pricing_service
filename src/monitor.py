from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from src.config import Settings, load_settings
from src.db import (
    connect,
    fetch_active,
    fetch_all_vins,
    fetch_inventory_rows,
    mark_removed,
    record_alert,
    record_price_change,
    record_snapshot,
    upsert_listing,
)
from src.scraper import Listing, scrape_listings
from src.sheets import append_history, sync_inventory
from src.telegram_alerts import (
    format_added,
    format_price_change,
    format_removed,
    format_summary,
    send_message,
)

logger = logging.getLogger(__name__)


@dataclass
class ChangeSet:
    added: list[Listing]
    removed: list[dict]
    price_changes: list[tuple[Listing, float | None]]
    seeded: bool


def _as_float(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _prices_differ(old, new) -> bool:
    left, right = _as_float(old), _as_float(new)
    if left is None or right is None:
        return left != right
    return abs(left - right) >= 0.01


def diff_listings(existing_active: dict, known_vins: set[str], listings: list[Listing]) -> ChangeSet:
    current_vins = {item.vin for item in listings}
    # New VINs and cars that came back after being removed both count as added.
    added = [item for item in listings if item.vin not in existing_active]
    removed = [row for vin, row in existing_active.items() if vin not in current_vins]
    price_changes: list[tuple[Listing, float | None]] = []
    for item in listings:
        previous = existing_active.get(item.vin)
        if not previous:
            continue
        old_price = previous.get("last_price") if previous.get("last_price") is not None else previous.get("price")
        if _prices_differ(old_price, item.price):
            price_changes.append((item, _as_float(old_price)))
    seeded = not known_vins
    if seeded:
        return ChangeSet(added=listings, removed=[], price_changes=[], seeded=True)
    return ChangeSet(added=added, removed=removed, price_changes=price_changes, seeded=False)


def persist(settings: Settings, listings: list[Listing], changes: ChangeSet, now: datetime) -> None:
    conn = connect(settings)
    try:
        known = fetch_all_vins(conn)
        for listing in listings:
            upsert_listing(conn, listing, now, is_new=listing.vin not in known)
        if not changes.seeded:
            mark_removed(conn, [row["vin"] for row in changes.removed], now)
            for listing, old_price in changes.price_changes:
                record_price_change(conn, listing.vin, old_price, listing.price, now)
        record_snapshot(
            conn,
            now,
            listing_count=len(listings),
            added=0 if changes.seeded else len(changes.added),
            removed=0 if changes.seeded else len(changes.removed),
            price_changes=0 if changes.seeded else len(changes.price_changes),
            notes="initial seed" if changes.seeded else None,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def notify(settings: Settings, changes: ChangeSet, total: int, now: datetime) -> None:
    events: list[dict] = []
    messages: list[tuple[str, str | None, str | None, str]] = []

    if changes.seeded:
        text = (
            "CarBravo monitor started\n"
            f"Seeded {total} listings from your search.\n"
            "I will alert on adds, removals, and price changes from the next check."
        )
        sent = send_message(settings, text)
        messages.append(("added", None, "Initial seed", text))
        _store_alerts(settings, now, messages, sent)
        return

    for listing in changes.added:
        text = format_added(listing)
        messages.append(("added", listing.vin, listing.title, text))
        events.append(
            {
                "time": now,
                "event": "added",
                "vin": listing.vin,
                "title": listing.title,
                "old_price": "",
                "new_price": listing.price,
                "url": listing.url,
            }
        )
    for row in changes.removed:
        text = format_removed(row)
        messages.append(("removed", row.get("vin"), row.get("title"), text))
        events.append(
            {
                "time": now,
                "event": "removed",
                "vin": row.get("vin"),
                "title": row.get("title"),
                "old_price": row.get("last_price") or row.get("price"),
                "new_price": "",
                "url": row.get("url"),
            }
        )
    for listing, old_price in changes.price_changes:
        text = format_price_change(listing, old_price)
        messages.append(("price_change", listing.vin, listing.title, text))
        events.append(
            {
                "time": now,
                "event": "price_change",
                "vin": listing.vin,
                "title": listing.title,
                "old_price": old_price,
                "new_price": listing.price,
                "url": listing.url,
            }
        )

    sent_any = False
    if messages:
        if len(changes.added) >= 50 and not changes.removed and not changes.price_changes:
            sent_any = send_message(
                settings,
                f"Search expanded. Saved {total} listings to the Excel file.\n"
                "Later checks will alert only for added, removed, or price-changed cars.",
            ) or sent_any
        else:
            for _type, _vin, _title, text in messages[:25]:
                sent_any = send_message(settings, text) or sent_any
            if len(messages) > 25:
                send_message(settings, f"...and {len(messages) - 25} more changes. See the Excel file.")
            send_message(
                settings,
                format_summary(len(changes.added), len(changes.removed), len(changes.price_changes), total),
            )
    _store_alerts(settings, now, messages, sent_any)
    append_history(settings, events)


def _store_alerts(settings: Settings, now: datetime, messages, sent: bool) -> None:
    conn = connect(settings)
    try:
        for event_type, vin, title, text in messages:
            record_alert(conn, now, event_type, vin, title, text, sent)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def run_once(settings: Settings | None = None) -> ChangeSet:
    settings = settings or load_settings()
    if not settings.db_ready:
        raise RuntimeError("Database settings are missing. Set DB_BACKEND=sqlite or fill MYSQL_* in .env")

    listings = scrape_listings(
        settings.search_url,
        headless=settings.headless,
        max_listings=settings.max_listings,
    )
    now = datetime.now()
    conn = connect(settings)
    try:
        existing = fetch_active(conn)
        known = fetch_all_vins(conn)
    finally:
        conn.close()

    changes = diff_listings(existing, known, listings)
    persist(settings, listings, changes, now)

    conn = connect(settings)
    try:
        inventory = fetch_inventory_rows(conn)
    finally:
        conn.close()
    sync_inventory(settings, inventory)
    notify(settings, changes, len(listings), now)
    logger.info(
        "Run complete: total=%s added=%s removed=%s price_changes=%s seeded=%s",
        len(listings),
        0 if changes.seeded else len(changes.added),
        0 if changes.seeded else len(changes.removed),
        0 if changes.seeded else len(changes.price_changes),
        changes.seeded,
    )
    return changes


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run_once()
