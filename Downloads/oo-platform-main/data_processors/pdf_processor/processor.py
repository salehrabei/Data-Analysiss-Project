from .schema import PDFProcessedDocument, PDFPage, PDFType
from ..base import DocumentType

import fitz
import os
import logging
from tqdm import tqdm

logger = logging.getLogger(__name__)


class PDFProcessor:
    """Processor for PDF files."""

    @staticmethod
    def process(
        pdf_path: str,
        pdf_type: PDFType = PDFType.OTHER,
        pdf_url: str = "",
    ) -> PDFProcessedDocument | None:
        """Process a PDF file and extract text + page images."""
        if not os.path.isfile(pdf_path):
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        logger.info(f"Opening PDF: {pdf_path}")
        doc = fitz.open(pdf_path)
        title = (
            doc.metadata.get("title", "").strip()
            or os.path.splitext(os.path.basename(pdf_path))[0]
        )
        logger.info(f"PDF title: '{title}' — {len(doc)} pages")

        # Check if the PDF is image-based.
        sample_size = min(20, len(doc))
        text_sample = "".join(doc[i].get_text() for i in range(sample_size))
        if not text_sample.strip():
            logger.warning(f"PDF is image-based, no extractable text: {pdf_path}")
            doc.close()
            # TODO: Implement image-based PDF processing.
            return None

        pages_dir = os.path.join(
            os.path.dirname(pdf_path),
            f"{os.path.splitext(os.path.basename(pdf_path))[0]}_pages",
        )
        os.makedirs(pages_dir, exist_ok=True)
        logger.info(f"Page images will be saved to: {pages_dir}")

        pages: list[PDFPage] = []
        for page in tqdm(doc, desc=f"Processing '{title}'", unit="page"):
            image_path = os.path.join(pages_dir, f"page_{page.number + 1}.png")
            page.get_pixmap().save(image_path)

            pages.append(
                PDFPage(
                    page_number=page.number + 1,
                    page_content=page.get_text(),
                    page_image_path=image_path,
                )
            )

        logger.info(f"Done — {len(pages)} pages extracted")
        doc.close()

        return PDFProcessedDocument(
            document_type=DocumentType.PDF,
            source=pdf_path,
            pdf_path=pdf_path,
            pdf_type=pdf_type,
            pdf_url=pdf_url,
            pdf_title=title,
            pdf_pages=pages,
        )
