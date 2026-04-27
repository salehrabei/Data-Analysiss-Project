import asyncio
import json
import sys
import os

from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from oo_agents.entity_agent.entity_agent import run
from core.entity_resolver import EntityResolver
from infrastructure.mongodb.mongo_handler import MongoDBHandler


async def main():
    news_id = "demo_001"
    news = "عاجل | المستشار العسكري للمرشد الإيراني: كنا نستعد لهذه المعركة لسنوات والمفاجآت لا تتوقف"

    print(f"News: {news}")
    print(f"News ID: {news_id}\n")
    print("Step 1: Extracting entities ...")
    print("Step 2: Resolving against registry ...\n")

    result = await run(news, news_id=news_id)
    print(json.dumps(result.model_dump(), indent=2, ensure_ascii=False))

    print("\n--- Querying news by resolved entity ---\n")
    with MongoDBHandler() as mongo:
        resolver = EntityResolver(mongo)
        for entity in result.entities:
            if entity.canonical_id:
                related = resolver.get_news_by_entity(entity.canonical_id)
                print(
                    f"  {entity.name_en} ({entity.canonical_id}) "
                    f"-> {related['total']} news item(s)"
                )


if __name__ == "__main__":
    asyncio.run(main())
