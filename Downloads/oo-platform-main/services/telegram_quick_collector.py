"""Lightweight Telegram collector — fetches only the last N new messages per source.

Designed for frequent polling (e.g. every minute via cron or the website
background task).  For each configured channel it looks up the highest
message_id already in MongoDB and fetches at most N messages after it,
then persists to MongoDB + ChromaDB.

Usage:
    python -m services.telegram_quick_collector                        # all channels, 5 msgs each
    python -m services.telegram_quick_collector --limit 10             # all channels, 10 msgs each
    python -m services.telegram_quick_collector --channel AjaNews      # one channel only
"""

import argparse
import asyncio
import logging

from dotenv import load_dotenv

load_dotenv()

from core.logging_config import setup_logging, notify_telegram
from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler
from infrastructure.redis.redis_pubsub import publish_news
from core.telegram_news_service import TelegramNewsService

setup_logging("quick_collector")
logger = logging.getLogger(__name__)


ANNOTATION_TIMEOUT_PER_ITEM = 30  # seconds per news item
ANNOTATION_TIMEOUT_TOTAL = 120  # seconds for the entire batch


async def _annotate_entities(mongo: MongoDBHandler, news_ids: list[str]) -> str:
    """Run entity annotation on the news items identified by *news_ids*."""
    from oo_agents.entity_agent.entity_agent import run as entity_run

    docs = mongo.find(
        "telegram_news",
        query={"id": {"$in": news_ids}, "text_content": {"$ne": None}},
        sort=[("timestamp", -1)],
    )

    if not docs:
        return "Entity annotation: no items with text to annotate."

    lines = [f"Entity annotation: {len(docs)} news item(s)\n"]
    annotated_count = 0
    skipped_count = 0
    deadline = asyncio.get_event_loop().time() + ANNOTATION_TIMEOUT_TOTAL

    for doc in docs:
        if asyncio.get_event_loop().time() >= deadline:
            remaining = len(docs) - annotated_count - skipped_count
            lines.append(
                f"  ⏱ Total timeout ({ANNOTATION_TIMEOUT_TOTAL}s) — skipping {remaining} remaining items."
            )
            break

        news_id = doc["id"]
        text = doc.get("text_content", "")
        if not text:
            continue

        try:
            result = await asyncio.wait_for(
                entity_run(text, news_id=news_id),
                timeout=ANNOTATION_TIMEOUT_PER_ITEM,
            )
            entity_names = [e.name_en for e in result.entities]
            snippet = text[:80].replace("\n", " ")
            lines.append(f"  {snippet}...")
            lines.append(f"    -> {', '.join(entity_names)}\n")
            annotated_count += 1
        except asyncio.TimeoutError:
            skipped_count += 1
            logger.warning("Entity annotation timed out for news_id=%s", news_id)
            lines.append(f"  [TIMEOUT] {news_id}")
        except Exception:
            skipped_count += 1
            logger.exception("Entity annotation failed for news_id=%s", news_id)

    lines.append(
        f"Annotated {annotated_count}/{len(docs)} items ({skipped_count} skipped)."
    )
    return "\n".join(lines)


def _publish_annotated(mongo: MongoDBHandler, news_ids: list[str]) -> None:
    """Re-fetch annotated docs from Mongo and publish to Redis."""
    docs = mongo.find("telegram_news", query={"id": {"$in": news_ids}})
    publish_news(docs)


async def run_quick_collection(
    channel_username: str | None = None,
    limit: int = 5,
) -> None:
    target = channel_username or "all channels"
    logger.info("Quick-collect: fetching up to %d new messages for %s", limit, target)
    try:
        with MongoDBHandler() as mongo:
            chroma = ChromaDBHandler()
            service = TelegramNewsService(mongo, chroma)
            result = await service.collect_latest(
                n=limit, channel_username=channel_username, publish=False
            )

            lines = [f"Quick-collect finished for {target}"]
            for source, count in result["sources"].items():
                logger.info("  %s: %d new items", source, count)
                lines.append(f"  {source}: {count} new items")
            lines.append(f"Total: {result['total']} items")

            summary = "\n".join(lines)
            logger.info("Quick-collect done — %d total items", result["total"])
            if result["total"] > 0:
                notify_telegram(summary)

            news_ids = result.get("news_ids", [])
            if news_ids:
                try:
                    logger.info(
                        "Starting entity annotation for %d items...", len(news_ids)
                    )
                    entity_summary = await _annotate_entities(mongo, news_ids)
                    logger.info("Entity annotation done")
                    notify_telegram(entity_summary)
                except Exception:
                    logger.exception(
                        "Entity annotation failed — publishing without tags"
                    )

                _publish_annotated(mongo, news_ids)

    except Exception:
        logger.exception("Quick-collect failed for %s", target)
        notify_telegram(f"Quick-collect FAILED for {target} — check logs")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Quick-collect latest Telegram messages"
    )
    parser.add_argument(
        "--channel",
        type=str,
        default=None,
        help="channel_username to collect (default: all configured channels)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="max messages to fetch per source (default: 5)",
    )
    args = parser.parse_args()
    asyncio.run(run_quick_collection(args.channel, args.limit))
