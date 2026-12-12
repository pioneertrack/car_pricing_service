from __future__ import annotations

import sys
from pathlib import Path

import mysql.connector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import load_settings  # noqa: E402


def main() -> None:
    settings = load_settings()
    schema = (ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")
    conn = mysql.connector.connect(
        host=settings.mysql_host,
        port=settings.mysql_port,
        user=settings.mysql_user,
        password=settings.mysql_password,
        autocommit=True,
    )
    cursor = conn.cursor()
    for statement in schema.split(";"):
        sql = statement.strip()
        if sql:
            cursor.execute(sql)
    cursor.close()
    conn.close()
    print(f"Initialized database '{settings.mysql_database}' on {settings.mysql_host}")


if __name__ == "__main__":
    main()
