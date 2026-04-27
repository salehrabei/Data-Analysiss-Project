"""MongoDB-backed session for the OpenAI Agents SDK."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from agents.memory.session import SessionABC

if TYPE_CHECKING:
    from agents.items import TResponseInputItem
    from pymongo.collection import Collection

logger = logging.getLogger(__name__)


class MongoSession(SessionABC):
    """Persists agent conversation history in MongoDB.

    Each Telegram chat gets a document keyed by ``_id = str(chat_id)``
    with an ``items`` array that holds the Responses-API input items.
    """

    def __init__(self, session_id: str, collection: Collection) -> None:
        self.session_id = session_id
        self._col = collection

    async def get_items(self, limit: int | None = None) -> list[TResponseInputItem]:
        doc = self._col.find_one({"_id": self.session_id}, {"items": 1})
        if not doc:
            return []
        items = doc.get("items", [])
        if limit is not None:
            items = items[-limit:]
        return items

    async def add_items(self, items: list[TResponseInputItem]) -> None:
        self._col.update_one(
            {"_id": self.session_id},
            {"$push": {"items": {"$each": items}}},
            upsert=True,
        )

    async def pop_item(self) -> TResponseInputItem | None:
        doc = self._col.find_one({"_id": self.session_id}, {"items": {"$slice": -1}})
        if not doc or not doc.get("items"):
            return None
        item = doc["items"][0]
        self._col.update_one(
            {"_id": self.session_id},
            {"$pop": {"items": 1}},
        )
        return item

    async def clear_session(self) -> None:
        self._col.delete_one({"_id": self.session_id})
        logger.info("Cleared session %s", self.session_id)
