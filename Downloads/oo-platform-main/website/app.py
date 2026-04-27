"""FastAPI application — OO landing page and live news feed."""

import asyncio
import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import uvicorn
from bson import ObjectId
from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

_BASE_DIR = Path(__file__).resolve().parent
_TEMPLATES_DIR = _BASE_DIR / "templates"
_STATIC_DIR = _BASE_DIR / "static"

NEWS_COLLECTION = "telegram_news"
WEB_SESSIONS_COLLECTION = "web_sessions"
INITIAL_LOAD_LIMIT = 50
WS_PING_INTERVAL = 30
SESSION_COOKIE_NAME = "oo_session_id"
SESSION_COOKIE_MAX_AGE = 60 * 60 * 24 * 365


# ---------------------------------------------------------------------------
# WebSocket connection manager
# ---------------------------------------------------------------------------


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.append(ws)
        logger.info("WS client connected (%d total)", len(self._connections))

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.remove(ws)
        logger.info("WS client disconnected (%d total)", len(self._connections))

    async def broadcast(self, message: str) -> None:
        stale: list[WebSocket] = []
        for ws in self._connections:
            try:
                await ws.send_text(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self._connections.remove(ws)

    @property
    def count(self) -> int:
        return len(self._connections)


manager = ConnectionManager()


# ---------------------------------------------------------------------------
# MongoDB helpers (lazy init so the app still starts without MONGO_URL)
# ---------------------------------------------------------------------------


def _get_mongo():
    from infrastructure.mongodb.mongo_handler import MongoDBHandler

    return MongoDBHandler()


def _serialize_news(doc: dict) -> dict:
    return {
        "id": doc.get("id"),
        "text_content": doc.get("text_content"),
        "source": doc.get("source"),
        "source_id": doc.get("source_id"),
        "timestamp": (
            doc["timestamp"].isoformat()
            if isinstance(doc.get("timestamp"), datetime)
            else doc.get("timestamp")
        ),
        "reference_urls": doc.get("reference_urls", []),
        "entity_tags": doc.get("entity_tags", []),
    }


# ---------------------------------------------------------------------------
# Web session helpers
# ---------------------------------------------------------------------------


def _get_or_create_session(request: Request, response: Response) -> dict:
    """Return an existing web session or create a new one, setting the cookie."""
    mongo = _get_mongo()
    sid = request.cookies.get(SESSION_COOKIE_NAME)
    session = None

    if sid:
        session = mongo.db[WEB_SESSIONS_COLLECTION].find_one({"_id": sid})

    if session:
        mongo.db[WEB_SESSIONS_COLLECTION].update_one(
            {"_id": sid}, {"$set": {"last_seen": datetime.now(timezone.utc)}}
        )
    else:
        sid = str(uuid.uuid4())
        session = {
            "_id": sid,
            "created_at": datetime.now(timezone.utc),
            "last_seen": datetime.now(timezone.utc),
            "preferences": {"disabled_sources": []},
        }
        mongo.db[WEB_SESSIONS_COLLECTION].insert_one(session)
        response.set_cookie(
            SESSION_COOKIE_NAME,
            sid,
            max_age=SESSION_COOKIE_MAX_AGE,
            httponly=True,
            samesite="lax",
        )

    mongo.close()
    return session


# ---------------------------------------------------------------------------
# Background Redis listener
# ---------------------------------------------------------------------------


async def _redis_listener() -> None:
    from infrastructure.redis.redis_pubsub import subscribe_news

    logger.info("Redis listener started")
    async for items in subscribe_news():
        if manager.count == 0:
            continue
        payload = json.dumps({"type": "new_items", "items": items})
        await manager.broadcast(payload)
        logger.info("Broadcast %d items to %d clients", len(items), manager.count)


# ---------------------------------------------------------------------------
# App lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_redis_listener())
    yield
    task.cancel()


app = FastAPI(title="OO Website", docs_url=None, redoc_url=None, lifespan=lifespan)

templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))
app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/", response_class=HTMLResponse)
async def landing_page(request: Request):
    return templates.TemplateResponse(request, "index.html")


@app.get("/feed", response_class=HTMLResponse)
async def feed_page(request: Request):
    return templates.TemplateResponse(request, "feed.html")


@app.get("/search", response_class=HTMLResponse)
async def search_page(request: Request):
    return templates.TemplateResponse(request, "search.html")


@app.get("/api/news")
async def get_news(before: str | None = None):
    """Return news items, optionally older than *before* (ISO timestamp)."""
    try:
        mongo = _get_mongo()
        query = {}
        if before:
            query["timestamp"] = {"$lt": before}
        docs = mongo.find(
            NEWS_COLLECTION,
            query=query or None,
            sort=[("timestamp", -1)],
            limit=INITIAL_LOAD_LIMIT,
        )
        mongo.close()
        items = [_serialize_news(d) for d in docs]
        return {"items": items, "has_more": len(items) == INITIAL_LOAD_LIMIT}
    except Exception:
        logger.exception("Error fetching news")
        return {"items": [], "has_more": False}


@app.get("/api/sources")
async def get_sources():
    try:
        mongo = _get_mongo()
        sources = mongo.db[NEWS_COLLECTION].distinct("source")
        mongo.close()
        return {"sources": sorted(sources)}
    except Exception:
        logger.exception("Error fetching sources")
        return {"sources": []}


@app.get("/api/session/preferences")
async def get_preferences(request: Request, response: Response):
    session = _get_or_create_session(request, response)
    return session.get("preferences", {"disabled_sources": []})


@app.patch("/api/session/preferences")
async def update_preferences(request: Request, response: Response):
    body = await request.json()
    session = _get_or_create_session(request, response)
    mongo = _get_mongo()
    mongo.db[WEB_SESSIONS_COLLECTION].update_one(
        {"_id": session["_id"]},
        {"$set": {"preferences.disabled_sources": body.get("disabled_sources", [])}},
    )
    mongo.close()
    return {"ok": True}


@app.websocket("/ws/feed")
async def ws_feed(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=WS_PING_INTERVAL)
            except asyncio.TimeoutError:
                await ws.send_text(json.dumps({"type": "ping"}))
    except (WebSocketDisconnect, Exception):
        try:
            manager.disconnect(ws)
        except ValueError:
            pass


class _SearchTimeFilter(BaseModel):
    type: str
    value: int | str


class _SearchBody(BaseModel):
    query: str = Field(..., min_length=1)
    search_type: str = "both"
    n_results: int = Field(10, ge=1, le=100)
    time_filter: _SearchTimeFilter | None = None
    source: str | None = None
    max_edits: int = Field(1, ge=0, le=2)


@app.post("/api/search")
async def api_search(body: _SearchBody):
    """Unified fuzzy + semantic search."""
    from core.telegram_news_service import TelegramNewsService
    from infrastructure.chromadb.chroma_handler import ChromaDBHandler
    from http_client.models import TimeFilter, TimeFilterType

    mongo = _get_mongo()
    chroma = None
    try:
        if body.search_type in ("semantic", "both"):
            chroma = ChromaDBHandler()

        service = TelegramNewsService(mongo, chroma)

        time_filter = None
        if body.time_filter:
            time_filter = TimeFilter(
                type=TimeFilterType(body.time_filter.type),
                value=body.time_filter.value,
            )

        result = service.unified_search(
            query=body.query,
            search_type=body.search_type,
            n_results=body.n_results,
            time_filter=time_filter,
            source=body.source,
            max_edits=body.max_edits,
        )

        if result.get("fuzzy_results"):
            result["fuzzy_results"] = [
                _serialize_news(d) for d in result["fuzzy_results"]
            ]

        return result
    except Exception:
        logger.exception("Search error")
        return {"error": "Search failed", "fuzzy_results": [], "semantic_results": []}
    finally:
        mongo.close()
        if chroma:
            chroma.close()


@app.get("/summary", response_class=HTMLResponse)
async def summary_page(request: Request):
    site_key = os.getenv("RECAPTCHA_SITE_KEY", "")
    return templates.TemplateResponse(
        request, "summary.html", {"recaptcha_site_key": site_key}
    )


class _SummaryBody(BaseModel):
    hours: int = Field(..., ge=1, le=72)
    keyword: str | None = None
    captcha_token: str = Field(..., min_length=1)


@app.post("/api/summary")
async def api_summary(body: _SummaryBody):
    """Stream an AI-generated news summary via SSE.

    Only the agent's final text output is streamed to the client.
    Tool calls and intermediate events are suppressed. Heartbeat
    pings are sent during tool execution to prevent proxy timeouts.
    """
    import httpx
    from fastapi.responses import StreamingResponse

    secret = os.getenv("RECAPTCHA_SECRET_KEY", "")
    if not secret:
        return Response(
            content=json.dumps({"error": "reCAPTCHA not configured"}),
            status_code=500,
            media_type="application/json",
        )

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://www.google.com/recaptcha/api/siteverify",
            data={"secret": secret, "response": body.captcha_token},
        )
        captcha_result = resp.json()

    if not captcha_result.get("success"):
        return Response(
            content=json.dumps({"error": "CAPTCHA verification failed"}),
            status_code=403,
            media_type="application/json",
        )

    query_parts = [f"Summarize the news from the last {body.hours} hour(s)."]
    if body.keyword:
        query_parts.append(f'Focus on news related to: "{body.keyword}".')
    query = " ".join(query_parts)

    async def stream():
        from agents import Runner
        from oo_agents.summary_agent.agent import summary_agent

        try:
            result = Runner.run_streamed(summary_agent, query)
            last_yield = asyncio.get_event_loop().time()

            async for event in result.stream_events():
                now = asyncio.get_event_loop().time()

                if (
                    event.type == "raw_response_event"
                    and hasattr(event.data, "type")
                    and event.data.type == "response.output_text.delta"
                    and hasattr(event.data, "delta")
                    and event.data.delta
                ):
                    yield f"data: {json.dumps({'text': event.data.delta})}\n\n"
                    last_yield = now
                elif now - last_yield >= 5:
                    yield ": heartbeat\n\n"
                    last_yield = now

            yield "data: [DONE]\n\n"
        except Exception:
            logger.exception("Summary streaming error")
            yield f"data: {json.dumps({'error': 'An error occurred during summarization'})}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/health")
async def health():
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
