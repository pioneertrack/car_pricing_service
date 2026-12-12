from __future__ import annotations

import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.config import load_settings  # noqa: E402


def main() -> None:
    settings = load_settings()
    if not settings.telegram_bot_token:
        print("Set TELEGRAM_BOT_TOKEN in .env first.")
        sys.exit(1)

    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/getUpdates"
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    updates = response.json().get("result", [])
    if not updates:
        print("No messages yet.")
        print("1. Open Telegram and search for the bot you created.")
        print("2. Press Start or send any message, such as hi.")
        print("3. Run this script again.")
        sys.exit(2)

    seen: set[str] = set()
    print("Chat IDs found:")
    for item in updates:
        message = item.get("message") or item.get("my_chat_member") or {}
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        username = chat.get("username")
        name = " ".join(part for part in [chat.get("first_name"), chat.get("last_name")] if part)
        key = str(chat_id)
        if not chat_id or key in seen:
            continue
        seen.add(key)
        print(f"  {chat_id}   @{username or '-'}   {name}")

    print("\nCopy the number into TELEGRAM_CHAT_ID in .env")


if __name__ == "__main__":
    main()
