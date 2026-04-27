from pydantic import BaseModel, Field
from datetime import datetime, timezone
from enum import Enum


class Media(BaseModel):
    """Media attachment on a Telegram message."""

    media_type: str
    telegram_url: str | None = None
    web_url: str | None = None
    local_path: str | None = None
    file_id: int | None = None
    file_size: int | None = None
    mime_type: str | None = None
    duration: float | None = None
    width: int | None = None
    height: int | None = None
    file_extension: str | None = None


class SourceType(str, Enum):
    TELEGRAM = "telegram"


class TelegramNews(BaseModel):
    """A single Telegram news item (possibly grouped from multiple messages)."""

    id: str
    text_content: str | None = None
    timestamp: datetime
    message_id: int
    source: str
    source_type: SourceType = SourceType.TELEGRAM
    source_id: str
    media: list[Media] | None = None
    grouped_id: int | None = None
    reference_urls: list[str] = Field(default_factory=list)
    collected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TgChannelSource(BaseModel):
    """A Telegram channel to collect from."""

    name: str
    channel_username: str


class TelegramCollectorConfig(BaseModel):
    """Top-level configuration for the Telegram collector."""

    sources: list[TgChannelSource]
