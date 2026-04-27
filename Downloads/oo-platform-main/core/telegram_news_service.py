import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler
from infrastructure.redis.redis_pubsub import publish_news
from collectors.telegram_collector.collector import TelegramCollector
from collectors.telegram_collector.models import (
    TelegramCollectorConfig,
    TelegramNews,
)
from core.arabic_fuzzy import build_fuzzy_pattern

logger = logging.getLogger(__name__)

COLLECTION = "telegram_news"
CONFIG_PATH = (
    Path(__file__).resolve().parent.parent
    / "collectors"
    / "telegram_collector"
    / "config.yaml"
)


def _serialize_doc(doc: dict) -> dict:
    """Convert MongoDB ObjectId fields to plain strings."""
    if doc and "_id" in doc:
        doc["_id"] = str(doc["_id"])
    return doc


def _parse_ts(value) -> datetime | None:
    """Parse a timestamp stored as datetime, int/float, or ISO string."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if isinstance(value, str):
        dt = datetime.fromisoformat(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return None


def _ts_gte_filter(cutoff: datetime) -> dict:
    """Build a MongoDB filter matching timestamps >= cutoff in any stored format."""
    return {
        "$or": [
            {"timestamp": {"$gte": cutoff}},
            {"timestamp": {"$gte": int(cutoff.timestamp())}},
            {"timestamp": {"$gte": cutoff.strftime("%Y-%m-%dT%H:%M:%S")}},
        ]
    }


class TelegramNewsService:
    def __init__(
        self,
        mongo: MongoDBHandler,
        chroma: ChromaDBHandler | None = None,
    ) -> None:
        self.mongo = mongo
        self.chroma = chroma

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------

    @staticmethod
    def load_config() -> TelegramCollectorConfig:
        with open(CONFIG_PATH) as f:
            raw = yaml.safe_load(f)
        return TelegramCollectorConfig(**raw)

    # ------------------------------------------------------------------
    # Collection (write path)
    # ------------------------------------------------------------------

    async def collect_and_store(
        self, channel_username: str | None = None, publish: bool = True
    ) -> dict:
        """Collect **new** news (oldest → newest) and persist each batch.

        Args:
            channel_username: If provided, only collect from this channel.
                Must match a ``channel_username`` in config.yaml.
                If *None*, all configured channels are collected.

        For each source the collector resumes from the last known message_id
        in MongoDB.  Every batch is saved to MongoDB and mirrored to ChromaDB
        immediately before the next batch is fetched.
        """
        config = self.load_config()
        collector = TelegramCollector()
        summary: dict[str, int] = {}
        collected_ids: list[str] = []

        sources = config.sources
        if channel_username:
            sources = [s for s in sources if s.channel_username == channel_username]
            if not sources:
                raise ValueError(
                    f"Channel '{channel_username}' not found in config. "
                    f"Available: {[s.channel_username for s in config.sources]}"
                )

        try:
            for source in sources:
                latest = self.mongo.find(
                    COLLECTION,
                    query={"source_id": source.channel_username},
                    projection={"message_id": 1},
                    sort=[("message_id", -1)],
                    limit=1,
                )
                since_id = latest[0]["message_id"] if latest else 0

                logger.info(
                    "Collecting %s (since message_id=%d)", source.name, since_id
                )

                source_count = 0
                async for batch in collector.collect_source_batches(
                    source, since_message_id=since_id
                ):
                    self._persist_batch(batch, publish=publish)
                    collected_ids.extend(n.id for n in batch)
                    source_count += len(batch)
                    logger.info(
                        "Persisted batch of %d from %s (total: %d)",
                        len(batch),
                        source.name,
                        source_count,
                    )

                summary[source.name] = source_count
        finally:
            await collector.disconnect()

        total = sum(summary.values())
        logger.info("Collection finished — %d total items", total)
        return {"sources": summary, "total": total, "news_ids": collected_ids}

    async def sweep_and_store(self, channel_username: str | None = None) -> dict:
        """Sweep channels from the oldest stored message down to message 0.

        Args:
            channel_username: If provided, only sweep this specific channel.
                Must match a ``channel_username`` in config.yaml.
                If *None*, all configured channels are swept.

        On first run (no data in MongoDB) the sweep starts from the channel's
        latest message.  On subsequent runs it **resumes** from the smallest
        ``message_id`` already stored for that source, so stopping and
        restarting is safe — it picks up exactly where it left off.

        Each batch is persisted to MongoDB + ChromaDB immediately.
        """
        config = self.load_config()
        collector = TelegramCollector()
        summary: dict[str, int] = {}

        sources = config.sources
        if channel_username:
            sources = [s for s in sources if s.channel_username == channel_username]
            if not sources:
                raise ValueError(
                    f"Channel '{channel_username}' not found in config. "
                    f"Available: {[s.channel_username for s in config.sources]}"
                )

        try:
            for source in sources:
                oldest = self.mongo.find(
                    COLLECTION,
                    query={"source_id": source.channel_username},
                    projection={"message_id": 1},
                    sort=[("message_id", 1)],
                    limit=1,
                )
                resume_from = oldest[0]["message_id"] if oldest else 0

                logger.info(
                    "Sweep %s (resuming from message_id=%d → 0)",
                    source.name,
                    resume_from,
                )

                source_count = 0
                async for batch in collector.sweep_source(
                    source, from_message_id=resume_from
                ):
                    self._persist_batch(batch)
                    source_count += len(batch)
                    logger.info(
                        "Sweep: persisted batch of %d from %s (total: %d)",
                        len(batch),
                        source.name,
                        source_count,
                    )

                summary[source.name] = source_count
                logger.info(
                    "Sweep complete for %s — %d items", source.name, source_count
                )
        finally:
            await collector.disconnect()

        total = sum(summary.values())
        logger.info("Sweep finished — %d total items", total)
        return {"sources": summary, "total": total}

    async def collect_latest(
        self, n: int = 5, channel_username: str | None = None, publish: bool = True
    ) -> dict:
        """Collect at most *n* new messages per source (lightweight poll).

        For each configured source, looks up the highest ``message_id``
        already stored in MongoDB and fetches up to *n* messages after it.
        Results are persisted to MongoDB + ChromaDB exactly like the full
        collector.
        """
        config = self.load_config()
        collector = TelegramCollector()
        summary: dict[str, int] = {}
        collected_ids: list[str] = []

        sources = config.sources
        if channel_username:
            sources = [s for s in sources if s.channel_username == channel_username]
            if not sources:
                raise ValueError(
                    f"Channel '{channel_username}' not found in config. "
                    f"Available: {[s.channel_username for s in config.sources]}"
                )

        try:
            for source in sources:
                latest = self.mongo.find(
                    COLLECTION,
                    query={"source_id": source.channel_username},
                    projection={"message_id": 1},
                    sort=[("message_id", -1)],
                    limit=1,
                )
                since_id = latest[0]["message_id"] if latest else 0

                batch = await collector.collect_n_from_source(
                    source, since_message_id=since_id, limit=n
                )
                if batch:
                    self._persist_batch(batch, publish=publish)
                    collected_ids.extend(item.id for item in batch)
                    logger.info(
                        "Quick-collect: persisted %d items from %s",
                        len(batch),
                        source.name,
                    )
                summary[source.name] = len(batch)
        finally:
            await collector.disconnect()

        total = sum(summary.values())
        logger.info("Quick-collect finished — %d total items", total)
        return {"sources": summary, "total": total, "news_ids": collected_ids}

    # ------------------------------------------------------------------
    # Batch persistence helpers
    # ------------------------------------------------------------------

    def _persist_batch(
        self, news_list: list[TelegramNews], publish: bool = True
    ) -> None:
        """Save a batch to MongoDB, mirror to ChromaDB, and optionally publish to Redis."""
        if not news_list:
            return

        docs = [n.model_dump(mode="json") for n in news_list]
        self.mongo.upsert_many(COLLECTION, docs, key_field="id")
        self._mirror_to_chroma(news_list)

        if publish:
            publish_news(docs)

    def _mirror_to_chroma(self, news_list: list[TelegramNews]) -> None:
        """Ingest news items that carry text into ChromaDB."""
        if not self.chroma:
            return

        text_items = [n for n in news_list if n.text_content]
        if not text_items:
            return

        ids = [n.id for n in text_items]
        documents = [n.text_content for n in text_items]
        metadatas = [
            {
                "source": n.source,
                "source_id": n.source_id,
                "message_id": n.message_id,
                "timestamp": int(n.timestamp.timestamp()),
            }
            for n in text_items
        ]
        self.chroma.ingest_texts(COLLECTION, ids, documents, metadatas)

    # ------------------------------------------------------------------
    # Queries (read path)
    # ------------------------------------------------------------------

    def list_news(
        self,
        page: int = 1,
        page_size: int = 20,
        source: str | None = None,
    ) -> dict:
        """Paginated listing, optionally filtered by *source* name."""
        skip = (page - 1) * page_size
        query = {"source": source} if source else None

        total = self.mongo.count(COLLECTION, query)
        docs = self.mongo.find(
            COLLECTION,
            query=query,
            skip=skip,
            limit=page_size,
            sort=[("timestamp", -1)],
        )

        return {
            "items": [_serialize_doc(d) for d in docs],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_news(self, news_id: str) -> dict | None:
        """Return a single news item by its composite *id* field."""
        doc = self.mongo.find_one(COLLECTION, {"id": news_id})
        return _serialize_doc(doc) if doc else None

    def get_latest(self, n: int = 10) -> list[dict]:
        docs = self.mongo.find(
            COLLECTION,
            sort=[("timestamp", -1)],
            limit=n,
        )
        return [_serialize_doc(d) for d in docs]

    def get_news_last_n_hours(self, n: int) -> list[dict]:
        """Return news from the last *n* hours (relative to newest item)."""
        latest = self.mongo.find(
            COLLECTION,
            sort=[("timestamp", -1)],
            limit=1,
        )
        if not latest or "timestamp" not in latest[0]:
            return []

        ref = _parse_ts(latest[0]["timestamp"])
        if ref is None:
            return []

        cutoff = ref - timedelta(hours=n)
        docs = self.mongo.find(
            COLLECTION,
            query=_ts_gte_filter(cutoff),
            sort=[("timestamp", -1)],
        )
        return [_serialize_doc(d) for d in docs]

    def search_text(
        self,
        text: str,
        n_days: int = 7,
    ) -> list[dict]:
        """Case-insensitive regex search over *text_content*."""
        latest = self.mongo.find(
            COLLECTION,
            sort=[("timestamp", -1)],
            limit=1,
        )
        if not latest or "timestamp" not in latest[0]:
            return []

        ref = _parse_ts(latest[0]["timestamp"])
        if ref is None:
            return []

        cutoff = ref - timedelta(days=n_days)
        docs = self.mongo.find(
            COLLECTION,
            query={
                "$and": [
                    {"text_content": {"$regex": text, "$options": "i"}},
                    _ts_gte_filter(cutoff),
                ]
            },
            sort=[("timestamp", -1)],
        )
        return [_serialize_doc(d) for d in docs]

    def get_news_since(self, since: datetime) -> list[dict]:
        """Return all news with ``timestamp >= since``."""
        cutoff = since if since.tzinfo else since.replace(tzinfo=timezone.utc)
        docs = self.mongo.find(
            COLLECTION,
            query=_ts_gte_filter(cutoff),
            sort=[("timestamp", -1)],
        )
        return [_serialize_doc(d) for d in docs]

    def search_text_since(self, text: str, since: datetime) -> list[dict]:
        """Case-insensitive regex search with an explicit datetime cutoff."""
        cutoff = since if since.tzinfo else since.replace(tzinfo=timezone.utc)
        docs = self.mongo.find(
            COLLECTION,
            query={
                "$and": [
                    {"text_content": {"$regex": text, "$options": "i"}},
                    _ts_gte_filter(cutoff),
                ]
            },
            sort=[("timestamp", -1)],
        )
        return [_serialize_doc(d) for d in docs]

    def search_text_last_n_hours(self, text: str, n_hours: int) -> list[dict]:
        """Case-insensitive regex search within the last *n_hours* from now."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=n_hours)
        return self.search_text_since(text, cutoff)

    def semantic_search(
        self,
        query: str,
        n_results: int = 10,
    ) -> dict:
        """Semantic search over news via ChromaDB embeddings."""
        if not self.chroma:
            raise RuntimeError("ChromaDB is not configured")
        return self.chroma.query(COLLECTION, query, n_results=n_results)

    def semantic_search_since(
        self,
        query: str,
        since: datetime,
        n_results: int = 10,
    ) -> dict:
        """Semantic search filtered to news with ``timestamp >= since``."""
        if not self.chroma:
            raise RuntimeError("ChromaDB is not configured")
        cutoff = since if since.tzinfo else since.replace(tzinfo=timezone.utc)
        where = {"timestamp": {"$gte": int(cutoff.timestamp())}}
        return self.chroma.query(COLLECTION, query, n_results=n_results, where=where)

    def semantic_search_last_n_hours(
        self,
        query: str,
        n_hours: int,
        n_results: int = 10,
    ) -> dict:
        """Semantic search within the last *n_hours* from now."""
        cutoff = datetime.now(timezone.utc) - timedelta(hours=n_hours)
        return self.semantic_search_since(query, cutoff, n_results=n_results)

    # ------------------------------------------------------------------
    # Unified search
    # ------------------------------------------------------------------

    @staticmethod
    def _resolve_cutoff(time_filter) -> datetime | None:
        """Convert a TimeFilter into a UTC datetime cutoff (or None)."""
        if time_filter is None:
            return None
        from http_client.models import TimeFilterType

        if time_filter.type == TimeFilterType.LAST_N_HOURS:
            return datetime.now(timezone.utc) - timedelta(hours=int(time_filter.value))
        if time_filter.type == TimeFilterType.LAST_N_DAYS:
            return datetime.now(timezone.utc) - timedelta(days=int(time_filter.value))
        if time_filter.type == TimeFilterType.SINCE:
            dt = datetime.fromisoformat(str(time_filter.value))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return None

    def fuzzy_search(
        self,
        query: str,
        *,
        cutoff: datetime | None = None,
        source: str | None = None,
        limit: int = 50,
        max_edits: int = 1,
    ) -> list[dict]:
        """Arabic-aware fuzzy text search over MongoDB."""
        pattern = build_fuzzy_pattern(query, max_edits=max_edits)
        if not pattern:
            return []

        filters: list[dict] = [
            {"text_content": {"$regex": pattern, "$options": "i"}},
        ]
        if cutoff:
            filters.append(_ts_gte_filter(cutoff))
        if source:
            filters.append({"source": source})

        mongo_query = {"$and": filters} if len(filters) > 1 else filters[0]
        docs = self.mongo.find(
            COLLECTION,
            query=mongo_query,
            sort=[("timestamp", -1)],
            limit=limit,
        )
        return [_serialize_doc(d) for d in docs]

    def unified_search(
        self,
        query: str,
        *,
        search_type: str = "both",
        n_results: int = 10,
        time_filter=None,
        source: str | None = None,
        max_edits: int = 1,
    ) -> dict:
        """Single entry point for fuzzy (Mongo) + semantic (ChromaDB) search."""
        cutoff = self._resolve_cutoff(time_filter)
        result: dict = {"query": query, "search_type": search_type}

        if time_filter:
            result["time_filter"] = {
                "type": time_filter.type.value,
                "value": time_filter.value,
            }

        if search_type in ("fuzzy", "both"):
            fuzzy = self.fuzzy_search(
                query,
                cutoff=cutoff,
                source=source,
                limit=n_results,
                max_edits=max_edits,
            )
            result["fuzzy_results"] = fuzzy
            result["fuzzy_count"] = len(fuzzy)

        if search_type in ("semantic", "both"):
            if not self.chroma:
                raise RuntimeError("ChromaDB is not configured")
            where = None
            if cutoff:
                where = {"timestamp": {"$gte": int(cutoff.timestamp())}}
            semantic = self.chroma.query(
                COLLECTION, query, n_results=n_results, where=where
            )
            docs = semantic.get("documents", [[]])[0]
            metas = semantic.get("metadatas", [[]])[0]
            dists = semantic.get("distances", [[]])[0]
            ids = semantic.get("ids", [[]])[0]

            formatted = []
            for doc_id, doc, meta, dist in zip(ids, docs, metas, dists):
                similarity = round(1 / (1 + dist) * 100, 1)
                formatted.append(
                    {
                        "id": doc_id,
                        "document": doc,
                        "source": (meta or {}).get("source"),
                        "timestamp": (meta or {}).get("timestamp"),
                        "distance": round(dist, 4),
                        "similarity": similarity,
                    }
                )
            formatted.sort(key=lambda x: x["distance"])
            result["semantic_results"] = formatted
            result["semantic_count"] = len(formatted)

        return result
