"""List all Telegram bot users stored in MongoDB.

Usage:
    python -m scripts.list_tg_users
"""

import os

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()


def main() -> None:
    url = os.getenv("MONGO_URL")
    if not url:
        print("ERROR: MONGO_URL is not set in .env")
        return

    client = MongoClient(url)
    db_name = os.getenv("MONGO_DATABASE") or client.get_database().name
    db = client[db_name]
    col = db["tg_users"]

    users = list(col.find().sort("last_seen", -1))

    if not users:
        print("No users found in 'tg_users' collection.")
        return

    print(f"\nFound {len(users)} user(s) in '{db_name}.tg_users':\n")
    print(
        f"{'User ID':<14} {'Username':<20} {'Name':<25} "
        f"{'Lang':<6} {'Premium':<8} {'First Seen':<22} {'Last Seen'}"
    )
    print("-" * 120)

    for u in users:
        name = f"{u.get('first_name', '')} {u.get('last_name', '') or ''}".strip()
        username = f"@{u['username']}" if u.get("username") else ""
        lang = u.get("language_code", "")
        premium = "Yes" if u.get("is_premium") else "No"
        first_seen = str(u.get("first_seen", ""))[:19]
        last_seen = str(u.get("last_seen", ""))[:19]

        print(
            f"{u.get('user_id', '?'):<14} {username:<20} {name:<25} "
            f"{lang:<6} {premium:<8} {first_seen:<22} {last_seen}"
        )

    client.close()


if __name__ == "__main__":
    main()
