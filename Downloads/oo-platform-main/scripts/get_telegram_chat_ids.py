"""Fetch chat IDs from recent messages sent to your Telegram bot.

Usage:
    1. Message your bot from Telegram (send anything, e.g. /start)
    2. Run:  python -m scripts.get_telegram_chat_ids
"""

import os
import json
import urllib.request

from dotenv import load_dotenv

load_dotenv()


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        print("ERROR: TELEGRAM_BOT_TOKEN is not set in .env")
        return

    url = f"https://api.telegram.org/bot{token}/getUpdates"
    resp = urllib.request.urlopen(url, timeout=10)
    data = json.loads(resp.read())

    if not data.get("ok"):
        print("API error:", data)
        return

    results = data.get("result", [])
    if not results:
        print("No messages found. Send a message to your bot first, then re-run.")
        return

    seen: dict[int, dict] = {}
    for update in results:
        msg = update.get("message") or update.get("edited_message") or {}
        chat = msg.get("chat", {})
        chat_id = chat.get("id")
        if chat_id and chat_id not in seen:
            seen[chat_id] = {
                "chat_id": chat_id,
                "type": chat.get("type", ""),
                "username": chat.get("username", ""),
                "first_name": chat.get("first_name", ""),
                "last_name": chat.get("last_name", ""),
                "title": chat.get("title", ""),
            }

    print(f"\nFound {len(seen)} chat(s):\n")
    print(f"{'Chat ID':<16} {'Type':<10} {'Username':<20} {'Name / Title'}")
    print("-" * 70)
    for info in seen.values():
        name = info["title"] or f"{info['first_name']} {info['last_name']}".strip()
        username = f"@{info['username']}" if info["username"] else ""
        print(f"{info['chat_id']:<16} {info['type']:<10} {username:<20} {name}")


if __name__ == "__main__":
    main()
