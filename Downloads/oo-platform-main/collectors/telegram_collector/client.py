import os
import logging

from telethon import TelegramClient

logger = logging.getLogger(__name__)


class TelegramClientWrapper:
    """Factory for authenticated Telethon clients."""

    @classmethod
    async def create(
        cls,
        session_name: str = "telegram_session",
    ) -> TelegramClient:
        api_id = os.getenv("TELEGRAM_API_ID")
        api_hash = os.getenv("TELEGRAM_API_HASH")

        if not api_id or not api_hash:
            raise ValueError(
                "TELEGRAM_API_ID and TELEGRAM_API_HASH environment variables must be set"
            )

        logger.info("Creating Telegram client (session=%s)", session_name)
        return TelegramClient(
            session=session_name,
            api_id=int(api_id),
            api_hash=api_hash,
        )
