from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler
from http_client.dependencies import get_mongo, get_chroma
from core.telegram_news_service import TelegramNewsService

router = APIRouter()


@router.get("/191d3da56f3de717")
def list_news(
    source: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    mongo: MongoDBHandler = Depends(get_mongo),
):
    """Paginated listing of all news, optionally filtered by source name.

    Returns a dict with ``items``, ``total``, ``page``, and ``page_size``.

    Query params:
        source (str, optional): Filter by source name (e.g. "Aja News").
        page (int): Page number, starting at 1. Default: 1.
        page_size (int): Items per page, 1-100. Default: 20.

    Example requests:
        GET /191d3da56f3de717
        GET /191d3da56f3de717?source=Aja%20News&page=2&page_size=10
    """
    service = TelegramNewsService(mongo)
    return service.list_news(page=page, page_size=page_size, source=source)


@router.get("/d87d8b3da62dd261")
def get_latest(
    n: int = Query(10, ge=1, le=200),
    mongo: MongoDBHandler = Depends(get_mongo),
):
    """Return the latest *n* news items sorted by timestamp descending.

    Returns a list of news documents.

    Query params:
        n (int): Number of items to return, 1-200. Default: 10.

    Example requests:
        GET /d87d8b3da62dd261
        GET /d87d8b3da62dd261?n=50
    """
    service = TelegramNewsService(mongo)
    return service.get_latest(n)


@router.get("/052e56739dd37d11/{n}")
def get_last_hours(
    n: int,
    mongo: MongoDBHandler = Depends(get_mongo),
):
    """Return all news from the last *n* hours.

    The cutoff is computed relative to the newest item's timestamp.
    Returns a list of news documents sorted by timestamp descending.

    Path params:
        n (int): Number of hours to look back, 1-168 (max 7 days).

    Example requests:
        GET /052e56739dd37d11/6      -> news from the last 6 hours
        GET /052e56739dd37d11/24     -> news from the last 24 hours
    """
    if n < 1 or n > 168:
        raise HTTPException(
            status_code=400, detail="n must be between 1 and 168 (7 days)"
        )
    service = TelegramNewsService(mongo)
    return service.get_news_last_n_hours(n)


@router.get("/1b56362a084435fe")
def get_news_since(
    since: datetime = Query(..., description="ISO 8601 datetime"),
    mongo: MongoDBHandler = Depends(get_mongo),
):
    """Return all news with a timestamp on or after *since*.

    Returns a list of news documents sorted by timestamp descending.
    The ``since`` value is compared against the news publish time,
    not the time the item was fetched.

    Query params:
        since (datetime): ISO 8601 datetime cutoff (inclusive).

    Example requests:
        GET /1b56362a084435fe?since=2026-03-01T00:00:00
        GET /1b56362a084435fe?since=2026-03-08T14:30:00
    """
    service = TelegramNewsService(mongo)
    return service.get_news_since(since)


@router.get("/238fab0d3d20026e")
def search_text(
    q: str = Query(..., min_length=1),
    days: int = Query(7, ge=1, le=365),
    mongo: MongoDBHandler = Depends(get_mongo),
):
    """Case-insensitive keyword search within the last *days* days.

    Searches the ``text_content`` field using regex.
    The time window is relative to the newest item's timestamp.
    Returns a list of matching news documents sorted by timestamp descending.

    Query params:
        q (str): Search keyword or phrase (case-insensitive).
        days (int): Number of days to look back, 1-365. Default: 7.

    Example requests:
        GET /238fab0d3d20026e?q=breaking
        GET /238fab0d3d20026e?q=oil%20prices&days=30
    """
    service = TelegramNewsService(mongo)
    return service.search_text(q, n_days=days)


@router.get("/8956f8a9f1634184")
def search_text_since(
    q: str = Query(..., min_length=1),
    since: datetime = Query(..., description="ISO 8601 datetime"),
    mongo: MongoDBHandler = Depends(get_mongo),
):
    """Case-insensitive keyword search for news on or after *since*.

    Searches the ``text_content`` field using regex.
    The ``since`` value is compared against the news publish time.
    Returns a list of matching news documents sorted by timestamp descending.

    Query params:
        q (str): Search keyword or phrase (case-insensitive).
        since (datetime): ISO 8601 datetime cutoff (inclusive).

    Example requests:
        GET /8956f8a9f1634184?q=election&since=2026-03-01T00:00:00
        GET /8956f8a9f1634184?q=earthquake&since=2026-03-08T12:00:00
    """
    service = TelegramNewsService(mongo)
    return service.search_text_since(q, since)


@router.get("/d7d8646604cb46aa/{n}")
def search_text_last_n_hours(
    n: int,
    q: str = Query(..., min_length=1),
    mongo: MongoDBHandler = Depends(get_mongo),
):
    """Case-insensitive keyword search within the last *n* hours.

    Searches the ``text_content`` field using regex.
    The cutoff is computed as ``now - n hours`` (UTC).
    Returns a list of matching news documents sorted by timestamp descending.

    Path params:
        n (int): Number of hours to look back, 1-168 (max 7 days).

    Query params:
        q (str): Search keyword or phrase (case-insensitive).

    Example requests:
        GET /d7d8646604cb46aa/12?q=breaking
        GET /d7d8646604cb46aa/48?q=oil%20prices
    """
    if n < 1 or n > 168:
        raise HTTPException(
            status_code=400, detail="n must be between 1 and 168 (7 days)"
        )
    service = TelegramNewsService(mongo)
    return service.search_text_last_n_hours(q, n)


@router.get("/33366a1fd0ce2568")
def semantic_search(
    q: str = Query(..., min_length=1),
    n: int = Query(10, ge=1, le=50),
    mongo: MongoDBHandler = Depends(get_mongo),
    chroma: ChromaDBHandler = Depends(get_chroma),
):
    """Semantic (embedding-based) search across all news.

    Uses ChromaDB vector similarity to find news items whose meaning
    is closest to the query, regardless of exact keyword matches.
    Returns ChromaDB query results with documents, distances, and metadata.

    Query params:
        q (str): Natural-language query.
        n (int): Number of results to return, 1-50. Default: 10.

    Example requests:
        GET /33366a1fd0ce2568?q=economic%20impact%20of%20sanctions
        GET /33366a1fd0ce2568?q=military%20conflict&n=20
    """
    service = TelegramNewsService(mongo, chroma)
    return service.semantic_search(q, n_results=n)


@router.get("/8046f86f8b2fbf4e")
def semantic_search_since(
    q: str = Query(..., min_length=1),
    since: datetime = Query(..., description="ISO 8601 datetime"),
    n: int = Query(10, ge=1, le=50),
    mongo: MongoDBHandler = Depends(get_mongo),
    chroma: ChromaDBHandler = Depends(get_chroma),
):
    """Semantic search filtered to news on or after *since*.

    Uses ChromaDB vector similarity with a metadata filter on ``timestamp``.
    The ``since`` value is compared against the news publish time.
    Returns ChromaDB query results with documents, distances, and metadata.

    Query params:
        q (str): Natural-language query.
        since (datetime): ISO 8601 datetime cutoff (inclusive).
        n (int): Number of results to return, 1-50. Default: 10.

    Example requests:
        GET /8046f86f8b2fbf4e?q=peace%20negotiations&since=2026-03-01T00:00:00
        GET /8046f86f8b2fbf4e?q=ceasefire&since=2026-03-05T00:00:00&n=20
    """
    service = TelegramNewsService(mongo, chroma)
    return service.semantic_search_since(q, since, n_results=n)


@router.get("/cb9f3aae615340af/{n}")
def semantic_search_last_n_hours(
    n: int,
    q: str = Query(..., min_length=1),
    n_results: int = Query(10, ge=1, le=50),
    mongo: MongoDBHandler = Depends(get_mongo),
    chroma: ChromaDBHandler = Depends(get_chroma),
):
    """Semantic search within the last *n* hours.

    Uses ChromaDB vector similarity with a metadata filter on ``timestamp``.
    The cutoff is computed as ``now - n hours`` (UTC).
    Returns ChromaDB query results with documents, distances, and metadata.

    Path params:
        n (int): Number of hours to look back, 1-168 (max 7 days).

    Query params:
        q (str): Natural-language query.
        n_results (int): Number of results to return, 1-50. Default: 10.

    Example requests:
        GET /cb9f3aae615340af/24?q=energy%20crisis
        GET /cb9f3aae615340af/72?q=diplomatic%20talks&n_results=25
    """
    if n < 1 or n > 168:
        raise HTTPException(
            status_code=400, detail="n must be between 1 and 168 (7 days)"
        )
    service = TelegramNewsService(mongo, chroma)
    return service.semantic_search_last_n_hours(q, n, n_results=n_results)


@router.get("/b1fb9b9e7d12ebf7/{news_id}")
def get_news(
    news_id: str,
    mongo: MongoDBHandler = Depends(get_mongo),
):
    """Return a single news item by its composite ID.

    The ID format is ``{channel_username}-{message_id}``
    (e.g. ``AjaNews-12345``).
    Returns 404 if no item matches.

    Path params:
        news_id (str): The composite news ID.

    Example requests:
        GET /b1fb9b9e7d12ebf7/AjaNews-12345
        GET /b1fb9b9e7d12ebf7/AlArabiya-67890
    """
    service = TelegramNewsService(mongo)
    doc = service.get_news(news_id)
    if not doc:
        raise HTTPException(status_code=404, detail="News item not found")
    return doc
