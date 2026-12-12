from __future__ import annotations

import logging

import requests

from src.config import Settings

logger = logging.getLogger(__name__)

API = "https://api.telegram.org"


def send_message(settings: Settings, text: str) -> bool:
    if not settings.telegram_ready:
        logger.warning("Telegram is not configured; skipping alert")
        return False
    url = f"{API}/bot{settings.telegram_bot_token}/sendMessage"
    try:
        response = requests.post(
            url,
            json={
                "chat_id": settings.telegram_chat_id,
                "text": text,
                "disable_web_page_preview": True,
            },
            timeout=20,
        )
        response.raise_for_status()
        return True
    except requests.RequestException:
        logger.exception("Telegram send failed")
        return False


def format_money(value) -> str:
    if value is None:
        return "n/a"
    try:
        return f"${float(value):,.0f}"
    except (TypeError, ValueError):
        return str(value)


def format_added(listing) -> str:
    return (
        "NEW listing\n"
        f"{listing.title or listing.vin}\n"
        f"Price: {format_money(listing.price)}\n"
        f"Mileage: {listing.mileage or 'n/a'}\n"
        f"Status: {listing.status or 'n/a'}\n"
        f"Location: {listing.address or 'n/a'}\n"
        f"VIN: {listing.vin}\n"
        f"{listing.url or ''}"
    )


def format_removed(row: dict) -> str:
    return (
        "REMOVED listing\n"
        f"{row.get('title') or row.get('vin')}\n"
        f"Last price: {format_money(row.get('last_price') or row.get('price'))}\n"
        f"VIN: {row.get('vin')}\n"
        f"{row.get('url') or ''}"
    )


def format_price_change(listing, old_price) -> str:
    direction = "dropped" if old_price and listing.price and listing.price < float(old_price) else "changed"
    return (
        f"PRICE {direction}\n"
        f"{listing.title or listing.vin}\n"
        f"{format_money(old_price)} → {format_money(listing.price)}\n"
        f"Mileage: {listing.mileage or 'n/a'}\n"
        f"VIN: {listing.vin}\n"
        f"{listing.url or ''}"
    )


def format_summary(added: int, removed: int, price_changes: int, total: int) -> str:
    return (
        "CarBravo check finished\n"
        f"Live listings: {total}\n"
        f"Added: {added} | Removed: {removed} | Price changes: {price_changes}"
    )
