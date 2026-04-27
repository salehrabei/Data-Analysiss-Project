from typing import List, Dict, Any

from dagster import (
    asset,
    AssetExecutionContext,
    MetadataValue,
    Output,
)

from ..resources.mongo_resource import MongoResource
from ..constants import (
    TELEGRAM_NEWS_COLLECTION,
    UPSERT_KEY_FIELD,
)


@asset(
    group_name="03_storage",
    description="Upsert processed messages into MongoDB",
    compute_kind="MongoDB",
)
def mongo_documents(
    context: AssetExecutionContext,
    processed_messages: List[Dict[str, Any]],
    mongodb: MongoResource,
) -> Output[List[Dict[str, Any]]]:
    """
    Collection: "telegram_news" (same as original)
    Key field: "id" (same as original)
    Uses upsert_many (same as _persist_batch)
    """
    context.log.info(
        f"Storing {len(processed_messages)} docs in MongoDB"
    )

    if not processed_messages:
        return Output(
            value=[],
            metadata={
                "upserted": MetadataValue.int(0),
                "status": MetadataValue.text("empty"),
            },
        )

    # Same as: self.mongo.upsert_many(COLLECTION, docs, key_field="id")
    result = mongodb.upsert_documents(
        collection=TELEGRAM_NEWS_COLLECTION,
        documents=processed_messages,
        key_field=UPSERT_KEY_FIELD,
    )

    context.log.info(
        f"MongoDB: upserted={result['upserted']}, "
        f"total={result['total']}"
    )

    return Output(
        value=processed_messages,
        metadata={
            "upserted": MetadataValue.int(
                result["upserted"]
            ),
            "total": MetadataValue.int(result["total"]),
            "collection": MetadataValue.text(
                TELEGRAM_NEWS_COLLECTION
            ),
            "status": MetadataValue.text("success"),
        },
    )