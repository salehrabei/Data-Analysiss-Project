"""Telegram channel sweep service.

Sweeps configured channels from the oldest stored message down to message 0,
persisting every batch to MongoDB + ChromaDB as it goes.  Re-running is
idempotent (upserts by news id).

Usage:
    python -m services.telegram_sweep                      # sweep all channels
    python -m services.telegram_sweep --channel AjaNews    # sweep one channel
"""

import argparse
import asyncio
import logging

from dotenv import load_dotenv

load_dotenv()

from core.logging_config import setup_logging
from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler
from core.telegram_news_service import TelegramNewsService

setup_logging("sweep")
logger = logging.getLogger(__name__)


async def run_sweep(channel_username: str | None = None) -> None:
    target = channel_username or "all channels"
    logger.info("Starting Telegram sweep for %s", target)

    with MongoDBHandler() as mongo:
        chroma = ChromaDBHandler()
        service = TelegramNewsService(mongo, chroma)
        result = await service.sweep_and_store(channel_username=channel_username)

    for source, count in result["sources"].items():
        logger.info("  %s: %d items", source, count)

    logger.info("Sweep finished — %d total items", result["total"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sweep Telegram channels")
    parser.add_argument(
        "--channel",
        type=str,
        default=None,
        help="channel_username to sweep (default: all configured channels)",
    )
    args = parser.parse_args()
    asyncio.run(run_sweep(args.channel))
