from __future__ import annotations

import json
import logging
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import ROOT_DIR, Settings
from src.scraper import Listing

logger = logging.getLogger(__name__)

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS vehicles (
  vin TEXT PRIMARY KEY,
  year INTEGER,
  make TEXT,
  model TEXT,
  series TEXT,
  brand TEXT,
  category TEXT,
  price REAL,
  mileage INTEGER,
  distance_miles REAL,
  address TEXT,
  dealer_name TEXT,
  status TEXT,
  url TEXT,
  title TEXT,
  extra_json TEXT,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  last_price REAL,
  is_active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS price_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  vin TEXT NOT NULL,
  old_price REAL,
  new_price REAL,
  changed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_at TEXT NOT NULL,
  listing_count INTEGER NOT NULL,
  added_count INTEGER NOT NULL,
  removed_count INTEGER NOT NULL,
  price_change_count INTEGER NOT NULL,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  event_type TEXT NOT NULL,
  vin TEXT,
  title TEXT,
  message TEXT NOT NULL,
  telegram_sent INTEGER NOT NULL DEFAULT 0
);
"""


class Db:
    def __init__(self, conn: Any, backend: str):
        self.conn = conn
        self.backend = backend

    def execute(self, sql: str, params: Any = None) -> Any:
        sql = _adapt_sql(self.backend, sql)
        cursor = self.conn.cursor(dictionary=True) if self.backend == "mysql" else self.conn.cursor()
        if params is None:
            cursor.execute(sql)
        else:
            cursor.execute(sql, params)
        return cursor

    def fetchall(self, sql: str, params: Any = None) -> list[dict[str, Any]]:
        cursor = self.execute(sql, params)
        if self.backend == "sqlite":
            rows = cursor.fetchall()
            cursor.close()
            return [dict(row) for row in rows]
        rows = cursor.fetchall()
        cursor.close()
        return list(rows)

    def commit(self) -> None:
        self.conn.commit()

    def rollback(self) -> None:
        self.conn.rollback()

    def close(self) -> None:
        self.conn.close()


def _adapt_sql(backend: str, sql: str) -> str:
    if backend != "sqlite":
        return sql
    sql = re.sub(r"%\((\w+)\)s", r":\1", sql)
    return sql.replace("%s", "?")


def connect(settings: Settings) -> Db:
    if settings.db_backend == "mysql":
        import mysql.connector

        raw = mysql.connector.connect(
            host=settings.mysql_host,
            port=settings.mysql_port,
            user=settings.mysql_user,
            password=settings.mysql_password,
            database=settings.mysql_database,
            autocommit=False,
        )
        return Db(raw, "mysql")

    path = Path(settings.sqlite_path)
    if not path.is_absolute():
        path = ROOT_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(path)
    raw.row_factory = sqlite3.Row
    db = Db(raw, "sqlite")
    raw.executescript(SQLITE_SCHEMA)
    raw.commit()
    return db


def fetch_active(conn: Db) -> dict[str, dict[str, Any]]:
    rows = conn.fetchall("SELECT * FROM vehicles WHERE is_active = 1")
    return {row["vin"]: row for row in rows}


def fetch_all_vins(conn: Db) -> set[str]:
    rows = conn.fetchall("SELECT vin FROM vehicles")
    return {row["vin"] for row in rows}


def upsert_listing(conn: Db, listing: Listing, now: datetime, is_new: bool) -> None:
    row = listing.to_row()
    extra = json.dumps(row.pop("extra_json") or {}, ensure_ascii=False)
    params = {**row, "extra_json": extra, "now": now}
    if is_new:
        conn.execute(
            """
            INSERT INTO vehicles (
              vin, year, make, model, series, brand, category, price, mileage,
              distance_miles, address, dealer_name, status, url, title, extra_json,
              first_seen, last_seen, last_price, is_active
            ) VALUES (
              %(vin)s, %(year)s, %(make)s, %(model)s, %(series)s, %(brand)s, %(category)s,
              %(price)s, %(mileage)s, %(distance_miles)s, %(address)s, %(dealer_name)s,
              %(status)s, %(url)s, %(title)s, %(extra_json)s, %(now)s, %(now)s, %(price)s, 1
            )
            """,
            params,
        )
    else:
        conn.execute(
            """
            UPDATE vehicles SET
              year=%(year)s, make=%(make)s, model=%(model)s, series=%(series)s,
              brand=%(brand)s, category=%(category)s, price=%(price)s, mileage=%(mileage)s,
              distance_miles=%(distance_miles)s, address=%(address)s, dealer_name=%(dealer_name)s,
              status=%(status)s, url=%(url)s, title=%(title)s, extra_json=%(extra_json)s,
              last_seen=%(now)s, last_price=%(price)s, is_active=1
            WHERE vin=%(vin)s
            """,
            params,
        )


def mark_removed(conn: Db, vins: list[str], now: datetime) -> None:
    if not vins:
        return
    placeholders = ", ".join(["%s"] * len(vins))
    conn.execute(
        f"UPDATE vehicles SET is_active=0, last_seen=%s WHERE vin IN ({placeholders})",
        [now, *vins],
    )


def record_price_change(
    conn: Db, vin: str, old_price: float | None, new_price: float | None, now: datetime
) -> None:
    conn.execute(
        """
        INSERT INTO price_history (vin, old_price, new_price, changed_at)
        VALUES (%s, %s, %s, %s)
        """,
        (vin, old_price, new_price, now),
    )


def record_snapshot(
    conn: Db,
    now: datetime,
    listing_count: int,
    added: int,
    removed: int,
    price_changes: int,
    notes: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO snapshots (run_at, listing_count, added_count, removed_count, price_change_count, notes)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (now, listing_count, added, removed, price_changes, notes),
    )


def record_alert(
    conn: Db,
    now: datetime,
    event_type: str,
    vin: str | None,
    title: str | None,
    message: str,
    telegram_sent: bool,
) -> None:
    conn.execute(
        """
        INSERT INTO alerts (created_at, event_type, vin, title, message, telegram_sent)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (now, event_type, vin, title, message, int(telegram_sent)),
    )


def fetch_inventory_rows(conn: Db) -> list[dict[str, Any]]:
    return conn.fetchall(
        """
        SELECT vin, year, make, model, series, brand, category, price, mileage,
               distance_miles, address, dealer_name, status, url, title,
               first_seen, last_seen, is_active
        FROM vehicles
        ORDER BY is_active DESC, price IS NULL, price ASC
        """
    )
