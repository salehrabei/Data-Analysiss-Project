import logging
from pathlib import Path

from bson import ObjectId

from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler
from data_processors.pdf_processor.processor import PDFProcessor
from data_processors.pdf_processor.schema import PDFType
from core.constants import DATA_DIR

logger = logging.getLogger(__name__)

COLLECTION_MAP = {
    PDFType.BOOK: "books_pdf",
    PDFType.PAPER: "papers_pdf",
    PDFType.OTHER: "other_pdf",
}

ALL_COLLECTIONS = list(COLLECTION_MAP.values())


def _to_relative(absolute_path: str) -> str:
    """Convert an absolute path to a path relative to DATA_DIR."""
    try:
        return str(Path(absolute_path).relative_to(DATA_DIR))
    except ValueError:
        return absolute_path


def _serialize_doc(doc: dict) -> dict:
    """Convert MongoDB _id (ObjectId) to a plain string."""
    if doc and "_id" in doc:
        doc["_id"] = str(doc["_id"])
    return doc


class PDFService:
    def __init__(self, mongo: MongoDBHandler, chroma: ChromaDBHandler | None = None):
        self.mongo = mongo
        self.chroma = chroma

    def _collection_for(self, pdf_type: PDFType) -> str:
        return COLLECTION_MAP[pdf_type]

    # -- commands ----------------------------------------------------------

    def process_and_store(
        self,
        pdf_path: str,
        pdf_type: PDFType,
        pdf_url: str = "",
    ) -> dict | None:
        result = PDFProcessor.process(pdf_path, pdf_type=pdf_type, pdf_url=pdf_url)
        if result is None:
            return None

        collection = self._collection_for(pdf_type)
        doc = result.model_dump(mode="json")
        doc["page_count"] = len(result.pdf_pages)

        doc["pdf_path"] = _to_relative(doc["pdf_path"])
        for page in doc["pdf_pages"]:
            page["page_image_path"] = _to_relative(page["page_image_path"])

        doc_id = self.mongo.insert_one(collection, doc)
        logger.info(f"Stored PDF '{result.pdf_title}' in '{collection}' (id={doc_id})")

        if self.chroma:
            self.chroma.ingest_pages(
                collection=collection,
                mongo_id=doc_id,
                pages=doc["pdf_pages"],
                metadata={
                    "pdf_title": doc["pdf_title"],
                    "pdf_type": doc["pdf_type"],
                },
            )

        return {
            "id": doc_id,
            "collection": collection,
            "title": result.pdf_title,
            "page_count": doc["page_count"],
        }

    def delete_pdf(self, pdf_id: str) -> bool:
        oid = ObjectId(pdf_id)
        for col in ALL_COLLECTIONS:
            if self.mongo.delete_one(col, {"_id": oid}):
                logger.info(f"Deleted PDF {pdf_id} from '{col}'")
                if self.chroma:
                    self.chroma.delete_document(col, pdf_id)
                return True
        return False

    # -- queries -----------------------------------------------------------

    def list_pdfs(
        self,
        pdf_type: PDFType | None,
        page: int,
        page_size: int,
    ) -> dict:
        skip = (page - 1) * page_size
        collections = [self._collection_for(pdf_type)] if pdf_type else ALL_COLLECTIONS

        items: list[dict] = []
        total = 0
        for col in collections:
            total += self.mongo.count(col)
            docs = self.mongo.find(
                col,
                projection={
                    "pdf_title": 1,
                    "pdf_type": 1,
                    "page_count": 1,
                    "processed_at": 1,
                },
                skip=skip,
                limit=page_size,
                sort=[("processed_at", -1)],
            )
            items.extend(_serialize_doc(d) for d in docs)

        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_pdf(self, pdf_id: str) -> dict | None:
        oid = ObjectId(pdf_id)
        for col in ALL_COLLECTIONS:
            doc = self.mongo.find_one(col, {"_id": oid})
            if doc:
                return _serialize_doc(doc)
        return None

    def get_page(self, pdf_id: str, page_number: int) -> dict | None:
        oid = ObjectId(pdf_id)
        for col in ALL_COLLECTIONS:
            doc = self.mongo.find_one(
                col,
                {"_id": oid},
                projection={"pdf_pages": {"$elemMatch": {"page_number": page_number}}},
            )
            if doc and doc.get("pdf_pages"):
                return doc["pdf_pages"][0]
        return None
