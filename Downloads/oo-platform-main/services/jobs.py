"""Cron / sync jobs.

Usage:
    python -m services.jobs
"""

import logging

from dotenv import load_dotenv

from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler
from infrastructure.chromadb.sync import sync_all

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def run_sync() -> None:
    logger.info("Starting MongoDB → ChromaDB sync")
    with MongoDBHandler() as mongo:
        chroma = ChromaDBHandler()
        results = sync_all(mongo, chroma)

    for collection, count in results.items():
        logger.info(f"  {collection}: {count} new documents")

    logger.info("Sync finished")


if __name__ == "__main__":
    run_sync()
