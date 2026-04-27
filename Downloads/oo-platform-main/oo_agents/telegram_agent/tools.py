from datetime import datetime, timedelta, timezone

from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler
from core.telegram_news_service import TelegramNewsService

_mongo: MongoDBHandler | None = None
_chroma: ChromaDBHandler | None = None


def init():
    """Pre-connect to MongoDB and ChromaDB. Call once at startup."""
    global _mongo, _chroma
    if _mongo is None:
        _mongo = MongoDBHandler()
    if _chroma is None:
        _chroma = ChromaDBHandler()


def _service(with_chroma: bool = False) -> TelegramNewsService:
    global _mongo, _chroma
    if _mongo is None:
        _mongo = MongoDBHandler()
    if with_chroma and _chroma is None:
        _chroma = ChromaDBHandler()
    return TelegramNewsService(_mongo, _chroma if with_chroma else None)


def _format_items(items: list[dict]) -> str:
    """Format a list of news dicts into a single readable text block."""
    if not items:
        return "No news items found."
    parts = []
    for item in items:
        source = item.get("source", "Unknown")
        timestamp = item.get("timestamp", "N/A")
        text_content = item.get("text_content", "")
        parts.append(f"[{timestamp}] ({source}) : {text_content}")
    return "\n---\n".join(parts)


def _format_single(item: dict | None) -> str:
    """Format a single news dict into readable text."""
    if item is None:
        return "No news item found."
    source = item.get("source", "Unknown")
    timestamp = item.get("timestamp", "N/A")
    text_content = item.get("text_content", "")
    return f"[{timestamp}] ({source})\n{text_content}"


def _format_semantic(results: dict) -> str:
    """Format ChromaDB semantic search results into readable text."""
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]
    if not documents:
        return "No results found."
    parts = []
    for doc, meta, dist in zip(documents, metadatas, distances):
        source = meta.get("source", "Unknown") if meta else "Unknown"
        timestamp = meta.get("timestamp", "N/A") if meta else "N/A"
        parts.append(f"[{timestamp}] ({source}) [similarity: {1 - dist:.3f}]\n{doc}")
    return "\n---\n".join(parts)


def get_latest_news(n: int = 10) -> str:
    """Return the latest N news items as a formatted text block, newest first.

    Use this as your starting point to understand what is happening right now.
    It returns the most recent items regardless of topic, giving you a broad
    overview of current events. Ideal for general briefings, catching up on
    the news cycle, or discovering trending topics before doing deeper searches.

    Args:
        n: Number of items to return (1-200).

    Returns:
        A single string with all news entries separated by dividers.
    """
    return _format_items(_service().get_latest(n))


def get_news_last_n_hours(n: int) -> str:
    """Return all news published within the last N hours.

    Retrieves every news item within a sliding time window, regardless of
    topic. Useful when you need full coverage of a recent period — for
    instance after finding a developing story through search and wanting
    to see everything published around the same time. The window is
    computed relative to the newest item in the database.

    Args:
        n: Number of hours to look back (1-168, max 7 days).

    Returns:
        A formatted text block of news entries, newest first.
    """
    return _format_items(_service().get_news_last_n_hours(n))


def get_news_since(since: datetime) -> str:
    """Return all news published on or after a specific datetime.

    Fetches all items from a fixed date onward. Use this when the user
    references a specific date as a starting point, or when you need to
    track everything published after a known event. The cutoff is compared
    against the original publish time, not when the item was stored.

    Args:
        since: Datetime cutoff (inclusive). Timezone-naive values are
            treated as UTC.

    Returns:
        A formatted text block of news entries, newest first.
    """
    return _format_items(_service().get_news_since(since))


def search_text_by_days(query: str, days: int = 7) -> str:
    """Case-insensitive keyword search within the last N days.

    Finds news items that contain an exact keyword match in their text.
    Best suited for proper nouns, names, places, and specific terms where
    you need literal matches rather than conceptual similarity. Use this
    after semantic search to drill down with precise keywords extracted
    from those results. Search one keyword at a time for best accuracy —
    call multiple times for different terms.

    Args:
        query: Keyword or phrase to search for (case-insensitive).
        days: Number of days to look back (1-365). Default: 7.

    Returns:
        A formatted text block of matching news entries, newest first.
    """
    return _format_items(_service().search_text(query, n_days=days))


def search_text_since(query: str, since: datetime) -> str:
    """Case-insensitive keyword search for news on or after a datetime.

    Combines exact keyword matching with a fixed date boundary. Use this
    when you need to find all mentions of a specific term from a known
    date onward — useful for narrowing broad keyword results to a
    relevant period or tracking a term's appearance after a specific event.

    Args:
        query: Single keyword to search for (case-insensitive).
        since: Datetime cutoff (inclusive). Timezone-naive values are
            treated as UTC.

    Returns:
        A formatted text block of matching news entries, newest first.
    """
    return _format_items(_service().search_text_since(query, since))


def search_text_last_n_hours(query: str, n: int) -> str:
    """Case-insensitive keyword search within the last N hours.

    Finds exact keyword matches within a recent sliding time window.
    Ideal for checking whether a specific term or name has appeared in
    very recent coverage, or for following up on breaking news by
    searching for key terms in the latest hours of reporting.

    Args:
        query: Single keyword to search for (case-insensitive).
        n: Number of hours to look back (1-168, max 7 days).

    Returns:
        A formatted text block of matching news entries, newest first.
    """
    return _format_items(_service().search_text_last_n_hours(query, n))


def semantic_search(query: str, n: int = 10) -> str:
    """Semantic (embedding-based) search across all news.

    Finds news by meaning rather than exact words, using vector similarity.
    This should be your primary discovery tool — it surfaces relevant
    articles even when they use different wording than the query. Run this
    first to understand what coverage exists on a topic, then follow up
    with text search using specific keywords extracted from the results
    for higher precision. Also effective when the query language differs
    from the news content language.

    Args:
        query: Natural-language query describing what you're looking for.
        n: Number of results to return (1-50). Default: 10.

    Returns:
        A formatted text block of results with similarity scores.
    """
    return _format_semantic(
        _service(with_chroma=True).semantic_search(query, n_results=n)
    )


def semantic_search_since(
    query: str,
    since: datetime,
    n: int = 10,
) -> str:
    """Semantic search filtered to news on or after a datetime.

    Combines meaning-based search with a fixed date boundary. Use this
    when you need conceptual relevance constrained to a specific period —
    for instance tracking how a topic evolved after a known event, or
    finding coverage of a theme that started on a particular date.

    Args:
        query: Natural-language query describing what you're looking for.
        since: Datetime cutoff (inclusive). Timezone-naive values are
            treated as UTC.
        n: Number of results to return (1-50). Default: 10.

    Returns:
        A formatted text block of results with similarity scores.
    """
    return _format_semantic(
        _service(with_chroma=True).semantic_search_since(query, since, n_results=n)
    )


def semantic_search_last_n_hours(
    query: str,
    n: int,
    n_results: int = 10,
) -> str:
    """Semantic search within the last N hours.

    Combines meaning-based search with a recent sliding time window.
    Use this when you need to find conceptually relevant coverage
    within a recent period — ideal for checking recent developments
    on a broad topic or following a developing story where exact
    keywords may vary across sources.

    Args:
        query: Natural-language query describing what you're looking for.
        n: Number of hours to look back (1-168, max 7 days).
        n_results: Number of results to return (1-50). Default: 10.

    Returns:
        A formatted text block of results with similarity scores.
    """
    return _format_semantic(
        _service(with_chroma=True).semantic_search_last_n_hours(
            query, n, n_results=n_results
        )
    )


def _newest_cutoff(svc: TelegramNewsService, hours: int) -> datetime | None:
    """Compute a cutoff datetime N hours before the newest item in the DB."""
    from core.telegram_news_service import COLLECTION, _parse_ts

    latest = svc.mongo.find(COLLECTION, sort=[("timestamp", -1)], limit=1)
    if not latest or "timestamp" not in latest[0]:
        return None
    ref = _parse_ts(latest[0]["timestamp"])
    if ref is None:
        return None
    return ref - timedelta(hours=hours)


def fuzzy_search(query: str, n: int = 30) -> str:
    """Arabic-aware fuzzy text search across all news (no time limit).

    Finds news items that approximately match the query text, tolerating
    common Arabic character confusions, missing/extra characters, and
    diacritics. Use this when you need to find mentions of Arabic names,
    places, or terms that may be spelled differently across sources.

    Args:
        query: Arabic text or keyword to search for.
        n: Maximum number of results to return (1-100). Default: 30.

    Returns:
        A formatted text block of matching news entries, newest first.
    """
    return _format_items(_service().fuzzy_search(query, limit=n))


def fuzzy_search_last_n_hours(query: str, hours: int, n: int = 30) -> str:
    """Arabic-aware fuzzy text search within the last N hours.

    Combines fuzzy matching with a recent sliding time window. Use this
    when searching for Arabic terms in recent coverage where exact
    spelling may vary.

    Args:
        query: Arabic text or keyword to search for.
        hours: Number of hours to look back (1-168).
        n: Maximum number of results to return (1-100). Default: 30.

    Returns:
        A formatted text block of matching news entries, newest first.
    """
    svc = _service()
    cutoff = _newest_cutoff(svc, hours)
    return _format_items(svc.fuzzy_search(query, cutoff=cutoff, limit=n))


def fuzzy_search_since(query: str, since: datetime, n: int = 30) -> str:
    """Arabic-aware fuzzy text search for news on or after a datetime.

    Combines fuzzy matching with a fixed date boundary.

    Args:
        query: Arabic text or keyword to search for.
        since: Datetime cutoff (inclusive). Timezone-naive values are
            treated as UTC.
        n: Maximum number of results to return (1-100). Default: 30.

    Returns:
        A formatted text block of matching news entries, newest first.
    """
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    return _format_items(_service().fuzzy_search(query, cutoff=since, limit=n))


def get_news_by_id(news_id: str) -> str:
    """Return a single news item by its composite ID.

    Retrieves the full content of one specific article. Use this when
    you already have a news ID from previous search results and need
    the complete text, or when the user references a particular article
    and you need to fetch its full details.

    Args:
        news_id: The composite news ID in format {channel_username}-{message_id}.

    Returns:
        The formatted news text, or a message if not found.
    """
    return _format_single(_service().get_news(news_id))
