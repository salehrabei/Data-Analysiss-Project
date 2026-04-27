import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv

load_dotenv()

from core.logging_config import setup_logging
from http_client import dependencies
from http_client.routers import telegram_news, search
from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler

setup_logging("web")
_logger = logging.getLogger("http_client.access")


@asynccontextmanager
async def lifespan(app: FastAPI):
    dependencies.mongo = MongoDBHandler()
    dependencies.chroma = ChromaDBHandler()
    yield
    dependencies.mongo.close()
    dependencies.chroma.close()


app = FastAPI(title="OO Platform API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000

    query = f"?{request.url.query}" if request.url.query else ""
    _logger.info(
        "%s %s%s -> %d (%.1fms)",
        request.method,
        request.url.path,
        query,
        response.status_code,
        elapsed_ms,
    )
    return response


app.mount(
    "/267ad4ec4a850914",
    StaticFiles(directory=str(dependencies.DATA_DIR)),
    name="static",
)


@app.get("/ded729c0bb44125b", tags=["Health"])
def health():
    return {"status": "ok"}


# app.include_router(pdfs.router, prefix="/api/pdfs", tags=["PDFs"])
app.include_router(
    telegram_news.router,
    prefix="/e5999e406a717c6e/90d74936a600ef87",
    tags=["Telegram News"],
)
app.include_router(
    search.router,
    prefix="/e5999e406a717c6e/4b2d9a7f3c1e8506",
    tags=["Search"],
)
