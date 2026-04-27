import os
import logging
from collections import defaultdict
from collections.abc import AsyncGenerator
from pathlib import Path

from telethon import TelegramClient, types

from collectors.telegram_collector.client import TelegramClientWrapper
from collectors.telegram_collector.models import (
    Media,
    SourceType,
    TelegramNews,
    TgChannelSource,
)

logger = logging.getLogger(__name__)

MEDIA_BASE = Path(__file__).resolve().parent.parent.parent / "data" / "telegram_media"

MIME_TO_EXT: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/gif": "gif",
    "image/webp": "webp",
    "video/mp4": "mp4",
    "video/mpeg": "mpeg",
    "video/webm": "webm",
    "audio/mpeg": "mp3",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "application/pdf": "pdf",
    "application/zip": "zip",
    "text/plain": "txt",
}


class TelegramCollector:
    """Fetches messages from Telegram channels via Telethon."""

    def __init__(self, client: TelegramClient | None = None) -> None:
        self.client = client

    async def ensure_connected(self) -> None:
        if self.client is None:
            self.client = await TelegramClientWrapper.create()
        if not self.client.is_connected():
            await self.client.start()
            logger.info("Telegram client connected")

    async def disconnect(self) -> None:
        if self.client and self.client.is_connected():
            await self.client.disconnect()

    # ------------------------------------------------------------------
    # Public collection entry-points
    # ------------------------------------------------------------------

    async def collect_from_source(
        self,
        source: TgChannelSource,
        since_message_id: int = 0,
        batch_size: int = 1000,
    ) -> list[TelegramNews]:
        """Collect all messages newer than *since_message_id* from *source*.

        Returns a list of :class:`TelegramNews` objects (one per message or
        grouped-media set).
        """
        await self.ensure_connected()

        channel = await self.client.get_entity(source.channel_username)

        latest_msgs = await self.client.get_messages(channel, limit=1)
        if not latest_msgs:
            logger.info("No messages in channel %s", source.name)
            return []

        channel_latest_id = latest_msgs[0].id
        logger.info(
            "Channel %s latest_id=%d, our cursor=%d",
            source.name,
            channel_latest_id,
            since_message_id,
        )

        if since_message_id >= channel_latest_id:
            logger.info("No new messages for %s", source.name)
            return []

        all_news: list[TelegramNews] = []
        current_min_id = since_message_id

        while current_min_id < channel_latest_id:
            messages = await self.client.get_messages(
                channel,
                limit=batch_size,
                min_id=current_min_id,
                reverse=True,
            )
            messages = [m for m in messages if m.id > current_min_id]

            if not messages:
                break

            logger.info(
                "Fetched %d messages (min_id=%d)", len(messages), current_min_id
            )

            batch = await self._process_messages(messages, source)
            all_news.extend(batch)

            current_min_id = max(m.id for m in messages)

        logger.info("Collected %d news items from %s", len(all_news), source.name)
        return all_news

    async def collect_source_batches(
        self,
        source: TgChannelSource,
        since_message_id: int = 0,
        batch_size: int = 1000,
    ) -> AsyncGenerator[list[TelegramNews], None]:
        """Async generator yielding batches from oldest to newest.

        Same logic as :meth:`collect_from_source` but yields each batch
        immediately so the caller can persist it before continuing.
        """
        await self.ensure_connected()

        channel = await self.client.get_entity(source.channel_username)
        latest_msgs = await self.client.get_messages(channel, limit=1)
        if not latest_msgs:
            logger.info("No messages in channel %s", source.name)
            return

        channel_latest_id = latest_msgs[0].id
        logger.info(
            "Channel %s latest_id=%d, our cursor=%d",
            source.name,
            channel_latest_id,
            since_message_id,
        )

        if since_message_id >= channel_latest_id:
            logger.info("No new messages for %s", source.name)
            return

        current_min_id = since_message_id

        while current_min_id < channel_latest_id:
            messages = await self.client.get_messages(
                channel,
                limit=batch_size,
                min_id=current_min_id,
                reverse=True,
            )
            messages = [m for m in messages if m.id > current_min_id]

            if not messages:
                break

            logger.info(
                "Fetched %d messages (min_id=%d)", len(messages), current_min_id
            )

            batch = await self._process_messages(messages, source)
            yield batch

            current_min_id = max(m.id for m in messages)

    async def collect_n_from_source(
        self,
        source: TgChannelSource,
        since_message_id: int = 0,
        limit: int = 5,
    ) -> list[TelegramNews]:
        """Fetch at most *limit* messages newer than *since_message_id*.

        Unlike :meth:`collect_from_source`, this makes a single API call
        and returns immediately — ideal for frequent, lightweight polling.
        """
        await self.ensure_connected()
        channel = await self.client.get_entity(source.channel_username)

        messages = await self.client.get_messages(
            channel,
            limit=limit,
            min_id=since_message_id,
            reverse=True,
        )
        messages = [m for m in messages if m.id > since_message_id]

        if not messages:
            logger.info(
                "No new messages for %s (since %d)", source.name, since_message_id
            )
            return []

        logger.info(
            "Quick-collect: %d messages from %s (ids %d–%d)",
            len(messages),
            source.name,
            messages[0].id,
            messages[-1].id,
        )
        return await self._process_messages(messages, source)

    async def sweep_source(
        self,
        source: TgChannelSource,
        from_message_id: int = 0,
        batch_size: int = 1000,
    ) -> AsyncGenerator[list[TelegramNews], None]:
        """Async generator that sweeps a channel **downward** toward message 0.

        Args:
            source: The channel to sweep.
            from_message_id: Start sweeping from this message-id downward.
                0 means start from the channel's very latest message.
                When resuming a previous sweep, pass the smallest message_id
                already stored in MongoDB so the sweep continues where it
                left off.
            batch_size: Number of messages per API call.

        Yields one batch of :class:`TelegramNews` at a time so the caller can
        persist each batch immediately.  The sweep ends when it reaches
        message-id 1 or the API returns no more messages.
        """
        await self.ensure_connected()

        channel = await self.client.get_entity(source.channel_username)
        latest_msgs = await self.client.get_messages(channel, limit=1)
        if not latest_msgs:
            logger.info("No messages in channel %s", source.name)
            return

        channel_latest_id = latest_msgs[0].id

        offset_id = from_message_id if from_message_id > 0 else 0
        start_label = offset_id if offset_id else channel_latest_id
        logger.info(
            "Starting sweep for %s (%d → 0)",
            source.name,
            start_label,
        )

        while True:
            messages = await self.client.get_messages(
                channel,
                limit=batch_size,
                offset_id=offset_id,
            )

            if not messages:
                break

            logger.info(
                "Sweep fetched %d messages (offset_id=%d, range %d–%d)",
                len(messages),
                offset_id,
                messages[-1].id,
                messages[0].id,
            )

            batch = await self._process_messages(messages, source)
            yield batch

            oldest_in_batch = min(m.id for m in messages)
            if oldest_in_batch <= 1:
                break
            offset_id = oldest_in_batch

        logger.info("Sweep finished for %s", source.name)

    # ------------------------------------------------------------------
    # Message processing
    # ------------------------------------------------------------------

    async def _process_messages(
        self,
        messages: list,
        source: TgChannelSource,
    ) -> list[TelegramNews]:
        grouped: dict[int, list] = defaultdict(list)
        for msg in messages:
            key = msg.grouped_id if msg.grouped_id else msg.id
            grouped[key].append(msg)

        news_list: list[TelegramNews] = []

        for _group_id, group_msgs in grouped.items():
            group_msgs.sort(key=lambda m: m.id)
            first = group_msgs[0]

            media_list: list[Media] = []
            for msg in group_msgs:
                if msg.media:
                    media = await self._extract_media(msg, source.channel_username)
                    if media:
                        media_list.append(media)

            text_content: str | None = None
            for msg in group_msgs:
                if msg.message:
                    text_content = msg.message
                    break

            if first.grouped_id:
                urls = [
                    f"https://t.me/{source.channel_username}/{m.id}" for m in group_msgs
                ]
            else:
                urls = [f"https://t.me/{source.channel_username}/{first.id}"]

            news = TelegramNews(
                id=f"{source.channel_username}-{first.id}",
                text_content=text_content,
                timestamp=first.date,
                message_id=first.id,
                source=source.name,
                source_type=SourceType.TELEGRAM,
                source_id=source.channel_username,
                media=media_list or None,
                grouped_id=first.grouped_id,
                reference_urls=urls,
            )
            news_list.append(news)

        return news_list

    # ------------------------------------------------------------------
    # Media extraction & download
    # ------------------------------------------------------------------

    async def _extract_media(
        self,
        message,
        channel_username: str,
    ) -> Media | None:
        if not message.media:
            return None

        telegram_url = f"https://t.me/{channel_username}/{message.id}"
        web_url = f"https://t.me/s/{channel_username}/{message.id}"

        channel_dir = MEDIA_BASE / channel_username
        channel_dir.mkdir(parents=True, exist_ok=True)

        if isinstance(message.media, types.MessageMediaPhoto):
            return await self._handle_photo(message, channel_dir, telegram_url, web_url)

        if isinstance(message.media, types.MessageMediaDocument):
            return await self._handle_document(
                message, channel_dir, telegram_url, web_url
            )

        if isinstance(message.media, types.MessageMediaWebPage):
            return Media(
                media_type="webpage",
                telegram_url=telegram_url,
                web_url=web_url,
            )

        logger.warning("Unsupported media type: %s", type(message.media).__name__)
        return Media(
            media_type=type(message.media).__name__,
            telegram_url=telegram_url,
            web_url=web_url,
        )

    async def _handle_photo(
        self, message, channel_dir: Path, telegram_url: str, web_url: str
    ) -> Media | None:
        photo = message.media.photo
        filename = f"msgid_{message.id}_mediaid_{photo.id}.jpg"
        file_path = channel_dir / filename

        try:
            await self.client.download_media(message, file=str(file_path))
            logger.debug("Downloaded photo to %s", file_path)
        except Exception as e:
            logger.error("Failed to download photo: %s", e)
            return None

        largest = max(
            (s for s in photo.sizes if hasattr(s, "w")),
            key=lambda s: s.w * s.h,
            default=None,
        )

        return Media(
            media_type="photo",
            telegram_url=telegram_url,
            web_url=web_url,
            local_path=str(file_path),
            file_id=photo.id,
            file_extension="jpg",
            width=largest.w if largest else None,
            height=largest.h if largest else None,
        )

    async def _handle_document(
        self, message, channel_dir: Path, telegram_url: str, web_url: str
    ) -> Media | None:
        doc = message.media.document
        media_type = "document"
        duration = None
        width = None
        height = None

        file_extension = MIME_TO_EXT.get(doc.mime_type, "bin")

        for attr in doc.attributes:
            if isinstance(attr, types.DocumentAttributeVideo):
                media_type = "video"
                duration = attr.duration
                width = attr.w
                height = attr.h
            elif isinstance(attr, types.DocumentAttributeAudio):
                media_type = "audio"
                duration = attr.duration
            elif isinstance(attr, types.DocumentAttributeFilename):
                ext = os.path.splitext(attr.file_name)[1]
                if ext:
                    file_extension = ext.lstrip(".")

        filename = f"msgid_{message.id}_mediaid_{doc.id}.{file_extension}"
        file_path = channel_dir / filename

        try:
            await self.client.download_media(message, file=str(file_path))
            logger.debug("Downloaded %s to %s", media_type, file_path)
        except Exception as e:
            logger.error("Failed to download %s: %s", media_type, e)
            return None

        return Media(
            media_type=media_type,
            telegram_url=telegram_url,
            web_url=web_url,
            local_path=str(file_path),
            file_id=doc.id,
            file_size=doc.size,
            file_extension=file_extension,
            mime_type=doc.mime_type,
            duration=duration,
            width=width,
            height=height,
        )
