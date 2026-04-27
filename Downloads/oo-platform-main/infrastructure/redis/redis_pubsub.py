"""Redis Pub/Sub helpers for the live news feed.

The collector calls ``publish_news()`` after inserting into MongoDB.
The website subscribes via ``subscribe_news()`` to push items to
WebSocket clients in real time.
"""

import json
import logging
import os
from datetime import datetime
from collections.abc import AsyncGenerator

import redis
import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

CHANNEL = "news:live"
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

SKIP_KEYS = {"_id"}


def _make_serializable(doc: dict) -> dict:
    """Strip non-serializable fields and convert datetimes to ISO strings."""
    out = {}
    for k, v in doc.items():
        if k in SKIP_KEYS:
            continue
        if isinstance(v, datetime):
            out[k] = v.isoformat()
        elif hasattr(v, "__str__") and type(v).__name__ == "ObjectId":
            continue
        else:
            out[k] = v
    return out


def publish_news(items: list[dict]) -> None:
    """Publish news items to the live channel (sync, for use in collectors)."""
    if not items:
        return
    try:
        r = redis.from_url(REDIS_URL)
        clean = [_make_serializable(item) for item in items]
        payload = json.dumps(clean)
        r.publish(CHANNEL, payload)
        r.close()
        logger.info("Published %d items to Redis channel '%s'", len(clean), CHANNEL)
    except Exception:
        logger.exception("Failed to publish to Redis")


async def subscribe_news() -> AsyncGenerator[list[dict], None]:
    """Async generator that yields batches of news items as they arrive."""
    r = aioredis.from_url(REDIS_URL)
    pubsub = r.pubsub()
    await pubsub.subscribe(CHANNEL)
    logger.info("Subscribed to Redis channel '%s'", CHANNEL)

    try:
        async for message in pubsub.listen():
            if message["type"] != "message":
                continue
            try:
                items = json.loads(message["data"])
                yield items
            except (json.JSONDecodeError, TypeError):
                logger.warning("Ignoring malformed message on '%s'", CHANNEL)
    finally:
        await pubsub.unsubscribe(CHANNEL)
        await r.aclose()
