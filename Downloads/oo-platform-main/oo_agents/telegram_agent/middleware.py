"""aiogram middlewares for the Telegram agent."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import Message, TelegramObject

logger = logging.getLogger(__name__)


class SaveUserMiddleware(BaseMiddleware):
    """Upserts Telegram user & chat info to MongoDB on every message."""

    def __init__(self, users_collection) -> None:
        self._col = users_collection
        super().__init__()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message) and event.from_user:
            user = event.from_user
            chat = event.chat
            doc = {
                "user_id": user.id,
                "is_bot": user.is_bot,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "username": user.username,
                "language_code": user.language_code,
                "is_premium": user.is_premium,
                "chat_id": chat.id,
                "chat_type": chat.type,
                "last_seen": datetime.now(timezone.utc),
            }
            self._col.update_one(
                {"user_id": user.id},
                {
                    "$set": doc,
                    "$setOnInsert": {"first_seen": datetime.now(timezone.utc)},
                },
                upsert=True,
            )
        return await handler(event, data)
