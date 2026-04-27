"""ChromaDB """
from typing import List, Dict, Any

from dagster import (
    asset,
    AssetExecutionContext,
    MetadataValue,
    Output,
)

from ..resources.chroma_resource import ChromaVectorResource
from ..constants import TELEGRAM_NEWS_COLLECTION


@asset(
    group_name="04_vectorization",
    description="Ingest into ChromaDB vector store",
    compute_kind="ChromaDB",
)
def vector_embeddings(
    context: AssetExecutionContext,
    mongo_documents: List[Dict[str, Any]],
    chromadb: ChromaVectorResource,
) -> Output[Dict[str, Any]]:
    if not mongo_documents:
        return Output(
            value={"ingested": 0},
            metadata={
                "ingested": MetadataValue.int(0),
            },
        )

    text_items = [
        doc for doc in mongo_documents
        if doc.get("text_content")
    ]

    if not text_items:
        return Output(
            value={"ingested": 0},
            metadata={
                "ingested": MetadataValue.int(0),
                "reason": MetadataValue.text("no_text"),
            },
        )

    ids = [doc["id"] for doc in text_items]
    documents = [doc["text_content"] for doc in text_items]
    metadatas = [
        {
            "source": doc.get("source", ""),
            "source_id": doc.get("source_id", ""),
            "message_id": doc.get("message_id", 0),
            "timestamp": doc.get("timestamp", ""),
        }
        for doc in text_items
    ]

    context.log.info(
        f"Ingesting {len(ids)} texts..."
    )

    try:
        ingested = chromadb.ingest_texts(
            collection=TELEGRAM_NEWS_COLLECTION,
            ids=ids,
            documents=documents,
            metadatas=metadatas,
        )

        context.log.info(f"Ingested {ingested}")

        return Output(
            value={"ingested": ingested},
            metadata={
                "ingested": MetadataValue.int(ingested),
                "total_input": MetadataValue.int(
                    len(mongo_documents)
                ),
                "with_text": MetadataValue.int(
                    len(text_items)
                ),
                "status": MetadataValue.text("success"),
            },
        )

    except Exception as e:
        context.log.warning(
            f"ChromaDB/HuggingFace error: {e}"
        )
        context.log.warning(
            "Skipping vectorization — "
            "check HF_API_KEY in .env"
        )

        return Output(
            value={"ingested": 0, "error": str(e)},
            metadata={
                "ingested": MetadataValue.int(0),
                "status": MetadataValue.text("failed"),
                "error": MetadataValue.text(str(e)),
                "fix": MetadataValue.text(
                    "Set valid HF_API_KEY in .env"
                ),
            },
        )