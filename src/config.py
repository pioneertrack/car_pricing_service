from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return default if raw in (None, "") else int(raw)


@dataclass(frozen=True)
class Settings:
    search_url: str
    check_interval_minutes: int
    headless: bool
    max_listings: int
    db_backend: str
    sqlite_path: str
    mysql_host: str
    mysql_port: int
    mysql_user: str
    mysql_password: str
    mysql_database: str
    google_service_account_file: Path
    google_spreadsheet_id: str
    google_inventory_sheet: str
    google_history_sheet: str
    telegram_bot_token: str
    telegram_chat_id: str

    @property
    def db_ready(self) -> bool:
        if self.db_backend == "sqlite":
            return True
        return bool(self.mysql_host and self.mysql_user and self.mysql_database)

    @property
    def sheets_ready(self) -> bool:
        return bool(self.google_spreadsheet_id) and self.google_service_account_file.exists()

    @property
    def telegram_ready(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


def load_settings() -> Settings:
    sa_file = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "credentials/google-service-account.json")
    sa_path = Path(sa_file)
    if not sa_path.is_absolute():
        sa_path = ROOT_DIR / sa_path

    return Settings(
        search_url=os.getenv(
            "SEARCH_URL",
            "https://www.carbravo.com/shopping/inventory/search"
            "?comparedVins=&dealerBac=&fuelEconomy=45%2C109"
            "&radius=250&sort=distance%2CASC&zipCode=64101",
        ),
        check_interval_minutes=_int("CHECK_INTERVAL_MINUTES", 30),
        headless=_bool("HEADLESS", True),
        max_listings=_int("MAX_LISTINGS", 400),
        db_backend=os.getenv("DB_BACKEND", "sqlite").strip().lower(),
        sqlite_path=os.getenv("SQLITE_PATH", "data/carbravo.sqlite3"),
        mysql_host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        mysql_port=_int("MYSQL_PORT", 3306),
        mysql_user=os.getenv("MYSQL_USER", "carbravo"),
        mysql_password=os.getenv("MYSQL_PASSWORD", ""),
        mysql_database=os.getenv("MYSQL_DATABASE", "carbravo"),
        google_service_account_file=sa_path,
        google_spreadsheet_id=os.getenv("GOOGLE_SPREADSHEET_ID", "").strip(),
        google_inventory_sheet=os.getenv("GOOGLE_INVENTORY_SHEET", "Inventory"),
        google_history_sheet=os.getenv("GOOGLE_HISTORY_SHEET", "Price History"),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
    )
