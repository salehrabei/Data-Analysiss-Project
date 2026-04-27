from fastapi import APIRouter, Depends, HTTPException

from infrastructure.mongodb.mongo_handler import MongoDBHandler
from infrastructure.chromadb.chroma_handler import ChromaDBHandler
from http_client.dependencies import get_mongo, get_chroma
from http_client.models import SearchRequest, SearchType
from core.telegram_news_service import TelegramNewsService

router = APIRouter()


@router.post("/a3f7b2c1d4e8f609")
def unified_search(
    body: SearchRequest,
    mongo: MongoDBHandler = Depends(get_mongo),
    chroma: ChromaDBHandler = Depends(get_chroma),
):
    """Unified search endpoint — fuzzy (MongoDB) and/or semantic (ChromaDB).

    Accepts a JSON body with:
        query (str): The search text.
        search_type (str): "fuzzy" | "semantic" | "both". Default: "both".
        n_results (int): Max results per search type, 1-100. Default: 10.
        time_filter (object|null): Optional time window.
            type: "last_n_hours" | "last_n_days" | "since"
            value: int (hours/days) or ISO-8601 string (for "since")
        source (str|null): Optional source name filter (fuzzy search only).
        max_edits (int): Fuzzy tolerance 0-2. Default: 1.

    Returns:
        A JSON object with fuzzy_results and/or semantic_results
        depending on search_type, each sorted newest-first.

    Example body:
        {
            "query": "الامارات",
            "search_type": "both",
            "n_results": 15,
            "time_filter": {"type": "last_n_days", "value": 3},
            "max_edits": 1
        }
    """
    needs_chroma = body.search_type in (SearchType.SEMANTIC, SearchType.BOTH)
    service = TelegramNewsService(mongo, chroma if needs_chroma else None)

    try:
        return service.unified_search(
            query=body.query,
            search_type=body.search_type.value,
            n_results=body.n_results,
            time_filter=body.time_filter,
            source=body.source,
            max_edits=body.max_edits,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
