"""Batch sync job: ingest any MongoDB documents missing from ChromaDB.

Can be run standalone:
    python -m infrastructure.chromadb.sync

Or imported and called from application code.
"""

import logging

from tqdm import tqdm

from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler

logger = logging.getLogger(__name__)

PDF_COLLECTIONS = ["books_pdf", "papers_pdf", "other_pdf"]
TELEGRAM_COLLECTION = "telegram_news"


def sync_collection(
    mongo: MongoDBHandler,
    chroma: ChromaDBHandler,
    collection: str,
) -> int:
    """Sync a single PDF collection from MongoDB to ChromaDB.

    Returns:
        Number of documents newly ingested.
    """
    docs = mongo.find(collection)
    ingested = 0

    for doc in tqdm(docs, desc=f"Syncing '{collection}'", unit="doc"):
        mongo_id = str(doc["_id"])

        if chroma.has_document(collection, mongo_id):
            continue

        metadata = {
            "pdf_title": doc.get("pdf_title", ""),
            "pdf_type": doc.get("pdf_type", ""),
        }

        pages = doc.get("pdf_pages", [])
        if not pages:
            logger.warning(f"Skipping '{mongo_id}' — no pages")
            continue

        chroma.ingest_pages(collection, mongo_id, pages, metadata)
        ingested += 1

    return ingested


def sync_telegram_news(
    mongo: MongoDBHandler,
    chroma: ChromaDBHandler,
) -> int:
    """Sync telegram_news from MongoDB to ChromaDB.

    Only items with non-empty text_content are ingested.

    Returns:
        Number of news items newly ingested.
    """
    docs = mongo.find(TELEGRAM_COLLECTION)
    ingested = 0

    ids: list[str] = []
    texts: list[str] = []
    metadatas: list[dict] = []

    for doc in tqdm(docs, desc=f"Syncing '{TELEGRAM_COLLECTION}'", unit="doc"):
        news_id = doc.get("id")
        if not news_id or not doc.get("text_content"):
            continue

        if chroma.has_id(TELEGRAM_COLLECTION, news_id):
            continue

        ids.append(news_id)
        texts.append(doc["text_content"])
        metadatas.append(
            {
                "source": doc.get("source", ""),
                "source_id": doc.get("source_id", ""),
                "message_id": doc.get("message_id", 0),
                "timestamp": (
                    int(doc["timestamp"].timestamp())
                    if hasattr(doc.get("timestamp"), "timestamp")
                    else doc.get("timestamp", 0)
                ),
            }
        )

    if ids:
        chroma.ingest_texts(TELEGRAM_COLLECTION, ids, texts, metadatas)
        ingested = len(ids)

    return ingested


def sync_all(mongo: MongoDBHandler, chroma: ChromaDBHandler) -> dict[str, int]:
    """Sync all collections. Returns a map of collection -> docs ingested."""
    results = {}

    for col in PDF_COLLECTIONS:
        count = sync_collection(mongo, chroma, col)
        results[col] = count
        logger.info(f"'{col}': {count} new documents ingested")

    tg_count = sync_telegram_news(mongo, chroma)
    results[TELEGRAM_COLLECTION] = tg_count
    logger.info(f"'{TELEGRAM_COLLECTION}': {tg_count} new documents ingested")

    total = sum(results.values())
    logger.info(f"Sync complete — {total} total documents ingested")
    return results


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.INFO)

    with MongoDBHandler() as mongo:
        chroma = ChromaDBHandler()
        sync_all(mongo, chroma)
