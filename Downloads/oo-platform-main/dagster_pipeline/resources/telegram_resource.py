# dagster_pipeline/resources/telegram_resource.py
"""
Dagster Resource wrapping TelegramCollector.
"""
import sys
import os
import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime

from dagster import ConfigurableResource, get_dagster_logger

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "..")
)

from collectors.telegram_collector.models import (
    TgChannelSource,
    TelegramNews,
)

logger = get_dagster_logger()


class TelegramCollectorResource(ConfigurableResource):
    """
    Uses direct Telethon client (same approach as test_telegram.py)
    """
    session_name: str = "telegram_session"
    channels: str = ""
    default_batch_size: int = 100
    default_quick_limit: int = 50
    collect_mode: str = "full"

    def get_channel_sources(self) -> List[TgChannelSource]:
        """Parse channel config"""
        sources = []
        for ch in self.channels.split(","):
            ch = ch.strip()
            if not ch:
                continue
            if ":" in ch:
                name, username = ch.split(":", 1)
            else:
                username = ch
                name = ch.replace("@", "")
            sources.append(
                TgChannelSource(
                    name=name.strip(),
                    channel_username=username.strip(),
                )
            )
        return sources

    async def _run_collection(
        self,
        mode: str = "full",
        since_ids: Optional[Dict[str, int]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Direct Telethon approach  same as test_telegram.py
        """
        from telethon import TelegramClient
        from dotenv import load_dotenv

        load_dotenv()

        api_id = int(os.getenv("TELEGRAM_API_ID"))
        api_hash = os.getenv("TELEGRAM_API_HASH")

        sources = self.get_channel_sources()
        if not sources:
            logger.warning("⚠️ No channels configured!")
            return []

        since_ids = since_ids or {}
        all_results = []

        # Create client directly — same as test_telegram.py
        client = TelegramClient(
            self.session_name, api_id, api_hash
        )

        try:
            await client.connect()

            if not await client.is_user_authorized():
                logger.error(
                    "Not authorized! "
                    "Run create_session.py first"
                )
                return []

            me = await client.get_me()
            logger.info(f"Logged in as: {me.first_name}")

            for source in sources:
                try:
                    since_id = since_ids.get(
                        source.channel_username, 0
                    )

                    logger.info(
                        f"📡 [{mode}] {source.name} "
                        f"({source.channel_username}) "
                        f"since={since_id}"
                    )

                    # Get entity
                    entity = await client.get_entity(
                        source.channel_username
                    )
                    logger.info(
                        f"   Found: {entity.title}"
                    )

                    # Fetch messages
                    if mode == "quick":
                        limit = self.default_quick_limit
                    else:
                        limit = self.default_batch_size

                    if since_id > 0:
                        messages = await client.get_messages(
                            entity,
                            limit=limit,
                            min_id=since_id,
                        )
                    else:
                        messages = await client.get_messages(
                            entity,
                            limit=limit,
                        )

                    logger.info(
                        f"   Fetched {len(messages)} messages"
                    )

                    # Convert to dicts
                    for msg in messages:
                        if not msg:
                            continue

                        doc = {
                            "id": (
                                f"{source.channel_username}"
                                f"-{msg.id}"
                            ),
                            "message_id": msg.id,
                            "text_content": msg.text,
                            "timestamp": (
                                msg.date.isoformat()
                                if msg.date
                                else None
                            ),
                            "source": source.name,
                            "source_type": "telegram",
                            "source_id": (
                                source.channel_username
                            ),
                            "media": None,
                            "grouped_id": msg.grouped_id,
                            "reference_urls": [
                                f"https://t.me/"
                                f"{source.channel_username}"
                                f"/{msg.id}"
                            ],
                            "collected_at": (
                                datetime.utcnow().isoformat()
                            ),
                            "has_media": (
                                msg.media is not None
                            ),
                            "has_text": bool(msg.text),
                            "views": msg.views or 0,
                            "forwards": msg.forwards or 0,
                        }
                        all_results.append(doc)

                    logger.info(
                        f" {len(messages)} from "
                        f"{source.name}"
                    )

                    # Delay between channels
                    await asyncio.sleep(2)

                except Exception as e:
                    logger.error(
                        f" {source.name}: {e}"
                    )
                    continue

        finally:
            await client.disconnect()

        logger.info(
            f"Total: {len(all_results)} items "
            f"from {len(sources)} channels"
        )
        return all_results

    def collect_all_channels(
        self,
        mode: Optional[str] = None,
        since_ids: Optional[Dict[str, int]] = None,
    ) -> List[Dict[str, Any]]:
        """Main entry for Dagster Asset"""
        use_mode = mode or self.collect_mode

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(
                self._run_collection(use_mode, since_ids)
            )
        finally:
            loop.close()