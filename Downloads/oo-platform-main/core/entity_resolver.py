"""Entity resolution data layer.

Provides the canonical entity registry in MongoDB.  Entity IDs are stored
directly on ``telegram_news`` documents via an ``entity_ids`` array field,
so querying "all news for entity X" is a single-collection lookup.
"""

import logging
from datetime import datetime, timezone

from bson import ObjectId

from core.arabic_fuzzy import build_fuzzy_pattern
from infrastructure.mongodb.mongo_handler import MongoDBHandler

logger = logging.getLogger(__name__)

ENTITIES_COLLECTION = "entities"
NEWS_COLLECTION = "telegram_news"


def _serialize(doc: dict) -> dict:
    if doc and "_id" in doc:
        doc["_id"] = str(doc["_id"])
    return doc


class EntityResolver:
    """Data-access layer for the canonical entity registry."""

    def __init__(self, mongo: MongoDBHandler) -> None:
        self.mongo = mongo
        self._ensure_indexes()

    # ------------------------------------------------------------------
    # Index setup
    # ------------------------------------------------------------------

    def _ensure_indexes(self) -> None:
        ent = self.mongo.db[ENTITIES_COLLECTION]
        ent.create_index("canonical_name_en", background=True)
        ent.create_index("canonical_name_ar", background=True)
        ent.create_index("aliases_en", background=True)
        ent.create_index("aliases_ar", background=True)

        self.mongo.db[NEWS_COLLECTION].create_index("entity_ids", background=True)

    # ------------------------------------------------------------------
    # Write operations (used by resolution agent tools)
    # ------------------------------------------------------------------

    def insert_canonical(self, entity) -> str:
        """Create a new canonical entity and return its ``_id`` as string."""
        now = datetime.now(timezone.utc)
        doc = {
            "canonical_name_en": entity.name_en,
            "canonical_name_ar": entity.name_ar,
            "entity_type": entity.entity_type.value,
            "description": entity.description,
            "country_en": entity.country_en,
            "country_ar": entity.country_ar,
            "aliases_en": [entity.name_en],
            "aliases_ar": [entity.name_ar],
            "created_at": now,
            "updated_at": now,
        }
        cid = self.mongo.insert_one(ENTITIES_COLLECTION, doc)
        logger.info("Created canonical entity %s (%s)", entity.name_en, cid)
        return cid

    def add_alias(self, entity_id: str, name_en: str, name_ar: str) -> None:
        """Append new surface forms to the alias arrays (idempotent)."""
        self.mongo.db[ENTITIES_COLLECTION].update_one(
            {"_id": ObjectId(entity_id)},
            {
                "$addToSet": {
                    "aliases_en": name_en,
                    "aliases_ar": name_ar,
                },
                "$set": {"updated_at": datetime.now(timezone.utc)},
            },
        )

    def link_news_entity(self, news_id: str, entity_id: str, name_en: str) -> None:
        """Add *entity_id* and a denormalized tag to the news document."""
        self.mongo.db[NEWS_COLLECTION].update_one(
            {"id": news_id},
            {
                "$addToSet": {
                    "entity_ids": entity_id,
                    "entity_tags": {"id": entity_id, "name": name_en},
                }
            },
        )

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    def search_entities(self, query: str, limit: int = 20) -> list[dict]:
        """Fuzzy search over the entity registry."""
        ar_pattern = build_fuzzy_pattern(query)
        en_pattern = build_fuzzy_pattern(query)

        conditions: list[dict] = []
        if ar_pattern:
            conditions.extend(
                [
                    {"canonical_name_ar": {"$regex": ar_pattern}},
                    {"aliases_ar": {"$regex": ar_pattern}},
                ]
            )
        if en_pattern:
            conditions.extend(
                [
                    {"canonical_name_en": {"$regex": en_pattern, "$options": "i"}},
                    {"aliases_en": {"$regex": en_pattern, "$options": "i"}},
                ]
            )

        if not conditions:
            return []

        docs = self.mongo.find(
            ENTITIES_COLLECTION,
            query={"$or": conditions},
            limit=limit,
        )
        return [_serialize(d) for d in docs]

    def get_news_by_entity(
        self,
        entity_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """Return all news items that have *entity_id* in their entity_ids array."""
        query = {"entity_ids": entity_id}
        total = self.mongo.count(NEWS_COLLECTION, query)
        skip = (page - 1) * page_size
        docs = self.mongo.find(
            NEWS_COLLECTION,
            query=query,
            sort=[("timestamp", -1)],
            skip=skip,
            limit=page_size,
        )
        return {
            "items": [_serialize(d) for d in docs],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_entity(self, entity_id: str) -> dict | None:
        """Fetch a single canonical entity by its ``_id``."""
        doc = self.mongo.find_one(
            ENTITIES_COLLECTION,
            {"_id": ObjectId(entity_id)},
        )
        return _serialize(doc) if doc else None

    def list_entities(
        self,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        """Paginated listing of all canonical entities."""
        skip = (page - 1) * page_size
        total = self.mongo.count(ENTITIES_COLLECTION)
        docs = self.mongo.find(
            ENTITIES_COLLECTION,
            skip=skip,
            limit=page_size,
            sort=[("canonical_name_en", 1)],
        )
        return {
            "items": [_serialize(d) for d in docs],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
