from __future__ import annotations

import csv
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import gspread
from google.oauth2.service_account import Credentials

from src.config import ROOT_DIR, Settings

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

INVENTORY_HEADERS = [
    "VIN",
    "Year",
    "Make",
    "Model",
    "Series",
    "Brand",
    "Category",
    "Price",
    "Mileage",
    "Distance (mi)",
    "Address",
    "Dealer",
    "Status",
    "URL",
    "Title",
    "First seen",
    "Last seen",
    "Active",
]

HISTORY_HEADERS = [
    "Time",
    "Event",
    "VIN",
    "Title",
    "Old price",
    "New price",
    "URL",
]


def _client(settings: Settings):
    creds = Credentials.from_service_account_file(
        str(settings.google_service_account_file), scopes=SCOPES
    )
    return gspread.authorize(creds)


def _worksheet(spreadsheet, title: str, headers: list[str]):
    try:
        sheet = spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        sheet = spreadsheet.add_worksheet(title=title, rows=2000, cols=len(headers))
        sheet.append_row(headers, value_input_option="USER_ENTERED")
        return sheet
    existing = sheet.row_values(1)
    if existing != headers:
        sheet.clear()
        sheet.append_row(headers, value_input_option="USER_ENTERED")
    return sheet


def _fmt(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if value is None:
        return ""
    return value


def inventory_rows(rows: list[dict[str, Any]]) -> list[list[Any]]:
    values = [INVENTORY_HEADERS]
    for row in rows:
        values.append(
            [
                _fmt(row.get("vin")),
                _fmt(row.get("year")),
                _fmt(row.get("make")),
                _fmt(row.get("model")),
                _fmt(row.get("series")),
                _fmt(row.get("brand")),
                _fmt(row.get("category")),
                _fmt(row.get("price")),
                _fmt(row.get("mileage")),
                _fmt(row.get("distance_miles")),
                _fmt(row.get("address")),
                _fmt(row.get("dealer_name")),
                _fmt(row.get("status")),
                _fmt(row.get("url")),
                _fmt(row.get("title")),
                _fmt(row.get("first_seen")),
                _fmt(row.get("last_seen")),
                "YES" if row.get("is_active") else "NO",
            ]
        )
    return values


def excel_path() -> Path:
    return ROOT_DIR / "data" / "CarBravo_Inventory.xlsx"


def write_local_csv(rows: list[dict[str, Any]], path: Path | None = None) -> Path:
    out = path or (ROOT_DIR / "data" / "CarBravo_Inventory.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    values = inventory_rows(rows)
    with out.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerows(values)
    logger.info("Wrote local spreadsheet %s", out)
    return out


def write_local_excel(rows: list[dict[str, Any]], path: Path | None = None) -> Path:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    out = path or excel_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    history_rows: list[list[Any]] = []
    if out.exists():
        existing = load_workbook(out)
        if "Price History" in existing.sheetnames:
            hist = existing["Price History"]
            history_rows = [list(row) for row in hist.iter_rows(min_row=2, values_only=True)]
        existing.close()

    workbook = Workbook()
    inventory = workbook.active
    inventory.title = "Inventory"
    values = inventory_rows(rows)
    for row in values:
        inventory.append(row)
    inventory.row_dimensions[1].font = Font(bold=True)
    inventory.auto_filter.ref = inventory.dimensions
    inventory.freeze_panes = "A2"
    for index, header in enumerate(INVENTORY_HEADERS, start=1):
        inventory.column_dimensions[get_column_letter(index)].width = max(12, min(28, len(header) + 4))

    history = workbook.create_sheet("Price History")
    history.append(HISTORY_HEADERS)
    history.row_dimensions[1].font = Font(bold=True)
    history.freeze_panes = "A2"
    for row in history_rows:
        history.append(row)
    for index, header in enumerate(HISTORY_HEADERS, start=1):
        history.column_dimensions[get_column_letter(index)].width = max(12, min(28, len(header) + 4))

    workbook.save(out)
    logger.info("Wrote local Excel file %s", out)
    return out


def append_local_history(events: list[dict[str, Any]], path: Path | None = None) -> None:
    if not events:
        return
    from openpyxl import load_workbook
    from openpyxl.styles import Font

    out = path or excel_path()
    if not out.exists():
        return
    workbook = load_workbook(out)
    if "Price History" not in workbook.sheetnames:
        sheet = workbook.create_sheet("Price History")
        sheet.append(HISTORY_HEADERS)
        sheet.row_dimensions[1].font = Font(bold=True)
    else:
        sheet = workbook["Price History"]
    for event in events:
        sheet.append(
            [
                _fmt(event.get("time")),
                _fmt(event.get("event")),
                _fmt(event.get("vin")),
                _fmt(event.get("title")),
                _fmt(event.get("old_price")),
                _fmt(event.get("new_price")),
                _fmt(event.get("url")),
            ]
        )
    workbook.save(out)


def sync_inventory(settings: Settings, rows: list[dict[str, Any]]) -> None:
    write_local_csv(rows)
    write_local_excel(rows)
    if not settings.sheets_ready:
        logger.warning("Google Sheets API is not configured; using local Excel file")
        return
    client = _client(settings)
    spreadsheet = client.open_by_key(settings.google_spreadsheet_id)
    sheet = _worksheet(spreadsheet, settings.google_inventory_sheet, INVENTORY_HEADERS)
    values = inventory_rows(rows)
    sheet.clear()
    sheet.update(values, value_input_option="USER_ENTERED")
    logger.info("Synced %s rows to Google Sheet '%s'", len(rows), settings.google_inventory_sheet)


def append_history(settings: Settings, events: list[dict[str, Any]]) -> None:
    append_local_history(events)
    if not events or not settings.sheets_ready:
        return
    client = _client(settings)
    spreadsheet = client.open_by_key(settings.google_spreadsheet_id)
    sheet = _worksheet(spreadsheet, settings.google_history_sheet, HISTORY_HEADERS)
    rows = [
        [
            _fmt(event.get("time")),
            _fmt(event.get("event")),
            _fmt(event.get("vin")),
            _fmt(event.get("title")),
            _fmt(event.get("old_price")),
            _fmt(event.get("new_price")),
            _fmt(event.get("url")),
        ]
        for event in events
    ]
    sheet.append_rows(rows, value_input_option="USER_ENTERED")
