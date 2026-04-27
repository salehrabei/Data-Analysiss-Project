from typing import List, Dict, Any

from dagster import (
    asset,
    AssetExecutionContext,
    MetadataValue,
    Output,
)

from ..resources.redis_resource import RedisPubSubResource


@asset(
    group_name="05_notification",
    description="Publish news to Redis (optional)",
    compute_kind="Redis",
)
def redis_published_news(
    context: AssetExecutionContext,
    mongo_documents: List[Dict[str, Any]],
    redis_pubsub: RedisPubSubResource,
) -> Output[int]:
   
    if not mongo_documents:
        return Output(
            value=0,
            metadata={
                "published": MetadataValue.int(0),
            },
        )

    try:
        published = redis_pubsub.publish(mongo_documents)
        context.log.info(
            f"Published {published} items to Redis"
        )
        return Output(
            value=published,
            metadata={
                "published": MetadataValue.int(published),
                "status": MetadataValue.text("success"),
            },
        )
    except Exception as e:
        context.log.warning(
            f"Redis not available,skipping: {e}"
        )
        return Output(
            value=0,
            metadata={
                "published": MetadataValue.int(0),
                "status": MetadataValue.text("redis_unavailable"),
                "note": MetadataValue.text(
                    "Redis not running — skipped"
                ),
            },
        )