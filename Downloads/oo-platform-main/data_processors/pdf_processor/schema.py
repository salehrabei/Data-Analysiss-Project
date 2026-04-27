from ..base import ProcessedDocument
from pydantic import BaseModel, Field
from enum import Enum


class PDFType(Enum):
    """Type of a PDF."""

    PAPER = "paper"
    BOOK = "book"
    OTHER = "other"


class PDFPage(BaseModel):
    """Page of a PDF."""

    page_number: int = Field(description="The number of the page.")
    page_content: str = Field(description="The content of the page.")
    page_image_path: str = Field(description="The path to the image of the page.")


class PDFProcessedDocument(ProcessedDocument):
    """Processed document for PDF."""

    pdf_path: str = Field(description="The path to the PDF file.")
    pdf_type: PDFType = Field(description="The type of the PDF (paper, book, other).")
    pdf_url: str = Field(description="The URL of the PDF if available.")
    pdf_title: str = Field(description="The title of the PDF.")
    pdf_pages: list[PDFPage] = Field(description="The pages of the PDF.")
