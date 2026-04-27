from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler
from http_client.dependencies import get_mongo, get_chroma
from core.pdf_service import PDFService
from data_processors.pdf_processor.schema import PDFType

router = APIRouter()


class ProcessPDFRequest(BaseModel):
    pdf_path: str
    pdf_type: PDFType = PDFType.OTHER
    pdf_url: str = ""


@router.get("/")
def list_pdfs(
    pdf_type: PDFType | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    mongo: MongoDBHandler = Depends(get_mongo),
):
    service = PDFService(mongo)
    return service.list_pdfs(pdf_type=pdf_type, page=page, page_size=page_size)


@router.get("/{pdf_id}")
def get_pdf(pdf_id: str, mongo: MongoDBHandler = Depends(get_mongo)):
    service = PDFService(mongo)
    doc = service.get_pdf(pdf_id)
    if not doc:
        raise HTTPException(status_code=404, detail="PDF not found")
    return doc


@router.get("/{pdf_id}/pages/{page_number}")
def get_page(
    pdf_id: str,
    page_number: int,
    mongo: MongoDBHandler = Depends(get_mongo),
):
    service = PDFService(mongo)
    page = service.get_page(pdf_id, page_number)
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")
    return page


@router.post("/", status_code=201)
def process_pdf(
    request: ProcessPDFRequest,
    mongo: MongoDBHandler = Depends(get_mongo),
    chroma: ChromaDBHandler = Depends(get_chroma),
):
    service = PDFService(mongo, chroma)
    result = service.process_and_store(
        pdf_path=request.pdf_path,
        pdf_type=request.pdf_type,
        pdf_url=request.pdf_url,
    )
    if result is None:
        raise HTTPException(
            status_code=422,
            detail="PDF is image-based with no extractable text",
        )
    return result


@router.delete("/{pdf_id}")
def delete_pdf(
    pdf_id: str,
    mongo: MongoDBHandler = Depends(get_mongo),
    chroma: ChromaDBHandler = Depends(get_chroma),
):
    service = PDFService(mongo, chroma)
    if not service.delete_pdf(pdf_id):
        raise HTTPException(status_code=404, detail="PDF not found")
    return {"detail": "PDF deleted"}
