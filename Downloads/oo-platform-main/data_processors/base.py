from pydantic import BaseModel, Field
from datetime import datetime, timezone

from enum import Enum


class DocumentType(Enum):
    """Type of the document."""

    PDF = "pdf"
    IMAGE = "image"
    VIDEO = "video"


class ProcessedDocument(BaseModel):
    document_type: DocumentType
    source: str = Field(description="The source of the document.")
    processed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
