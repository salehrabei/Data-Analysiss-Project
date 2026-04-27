"""List all Telegram agent sessions stored in MongoDB.

Usage:
    python -m scripts.list_tg_sessions
"""

import os

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()


def _extract_preview(item: dict, max_len: int = 100) -> str:
    """Extract a human-readable preview from any Responses-API input item."""
    item_type = item.get("type", "")

    if item_type == "function_call":
        name = item.get("name", "?")
        args = item.get("arguments", "")
        return f"{name}({args[:max_len - len(name) - 2]})"

    if item_type == "function_call_output":
        output = item.get("output", "")
        return output[:max_len].replace("\n", " ")

    content = item.get("content", "")
    if isinstance(content, str):
        return content[:max_len].replace("\n", " ")
    if isinstance(content, list):
        for part in content:
            if isinstance(part, dict):
                text = part.get("text") or part.get("content", "")
                if text:
                    return text[:max_len].replace("\n", " ")
    return str(content)[:max_len] if content else ""


def main() -> None:
    url = os.getenv("MONGO_URL")
    if not url:
        print("ERROR: MONGO_URL is not set in .env")
        return

    client = MongoClient(url)
    db_name = os.getenv("MONGO_DATABASE") or client.get_database().name
    db = client[db_name]
    col = db["tg_agent_sessions"]

    sessions = list(col.find())

    if not sessions:
        print("No sessions found in 'tg_agent_sessions' collection.")
        return

    print(f"\nFound {len(sessions)} session(s) in '{db_name}.tg_agent_sessions':\n")
    print(f"{'Chat ID':<16} {'Items':<10} {'Last Item Type':<22} {'Last Item Preview'}")
    print("-" * 110)

    for s in sessions:
        chat_id = s.get("_id", "?")
        items = s.get("items", [])
        count = len(items)

        last_type = ""
        preview = ""
        if items:
            last = items[-1]
            last_type = last.get("type", last.get("role", "?"))
            preview = _extract_preview(last, max_len=60)

        print(f"{chat_id:<16} {count:<10} {last_type:<22} {preview}")

    print("\n--- Details ---\n")
    for s in sessions:
        chat_id = s.get("_id", "?")
        items = s.get("items", [])
        print(f"Session {chat_id}  ({len(items)} items):")
        for i, item in enumerate(items):
            item_type = item.get("type", item.get("role", "?"))
            preview = _extract_preview(item)
            print(f"  [{i:>3}] {item_type:<22} {preview}")
        print()

    client.close()


if __name__ == "__main__":
    main()
