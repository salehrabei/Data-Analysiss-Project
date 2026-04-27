"""List all canonical entities stored in MongoDB with full details.

Usage:
    python -m scripts.list_entities
"""

import os

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

ENTITIES_COLLECTION = "entities"
NEWS_COLLECTION = "telegram_news"


def main() -> None:
    url = os.getenv("MONGO_URL")
    if not url:
        print("ERROR: MONGO_URL is not set in .env")
        return

    client = MongoClient(url)
    db_name = os.getenv("MONGO_DATABASE") or client.get_database().name
    db = client[db_name]

    entities = list(db[ENTITIES_COLLECTION].find().sort("canonical_name_en", 1))

    if not entities:
        print("No entities found in the registry.")
        client.close()
        return

    news_counts: dict[str, int] = {}
    for ent in entities:
        eid = str(ent["_id"])
        news_counts[eid] = db[NEWS_COLLECTION].count_documents({"entity_ids": eid})

    print(f"\n{'=' * 100}")
    print(
        f"  Canonical Entity Registry  —  {len(entities)} entit{'y' if len(entities) == 1 else 'ies'}"
    )
    print(f"{'=' * 100}\n")

    for i, e in enumerate(entities, 1):
        eid = str(e["_id"])
        n_news = news_counts.get(eid, 0)

        print(
            f"  [{i}]  {e.get('canonical_name_en', '?')}  /  {e.get('canonical_name_ar', '?')}"
        )
        print(f"        ID            : {eid}")
        print(f"        Type          : {e.get('entity_type', '?')}")
        print(
            f"        Country       : {e.get('country_en', '?')}  /  {e.get('country_ar', '?')}"
        )
        print(f"        Description   : {e.get('description', '-')}")
        print(f"        Aliases (EN)  : {', '.join(e.get('aliases_en', []))}")
        print(f"        Aliases (AR)  : {', '.join(e.get('aliases_ar', []))}")
        print(f"        Linked news   : {n_news}")
        print(f"        Created       : {str(e.get('created_at', ''))[:19]}")
        print(f"        Updated       : {str(e.get('updated_at', ''))[:19]}")
        print()

    print(f"{'=' * 100}")
    total_links = sum(news_counts.values())
    print(f"  Total: {len(entities)} entities, {total_links} news links")
    print(f"{'=' * 100}\n")

    client.close()


if __name__ == "__main__":
    main()
