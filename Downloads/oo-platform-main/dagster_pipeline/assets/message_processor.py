"""
This asset does validation, filtering, and enrichment.
"""
from datetime import datetime
from typing import List, Dict, Any

from dagster import (
    asset,
    AssetExecutionContext,
    MetadataValue,
    Output,
)


@asset(
    group_name="01_ingestion",
    description="Process and filter messages",
)
def processed_messages(
    context: AssetExecutionContext,
    raw_telegram_messages: List[Dict[str, Any]],
) -> Output[List[Dict[str, Any]]]:
    """
    Filter, validate, and enrich messages.
    """
    context.log.info(
        f"Processing {len(raw_telegram_messages)} messages"
    )

    processed = []
    skipped_no_text = 0
    skipped_duplicate = 0
    seen_ids = set()

    for msg in raw_telegram_messages:
        # Check both field names
        text = msg.get("text") or msg.get("text_content") or ""
        msg_id = msg.get("id", "")

        # Skip duplicates
        if msg_id in seen_ids:
            skipped_duplicate += 1
            continue
        seen_ids.add(msg_id)

        # Skip messages without text
        if len(text.strip()) < 5:
            skipped_no_text += 1
            continue

        
        msg["text"] = text
        msg["has_text"] = True
        msg["text_length"] = len(text)
        msg["word_count"] = len(text.split())
        msg["processed_at"] = datetime.utcnow().isoformat()

        processed.append(msg)

    # Stats per source
    sources = {}
    for doc in processed:
        src = doc.get("source", "unknown")
        sources[src] = sources.get(src, 0) + 1

    context.log.info(f"Processed: {len(processed)}")
    context.log.info(f"No text: {skipped_no_text}")
    context.log.info(f"Duplicates: {skipped_duplicate}")

    return Output(
        value=processed,
        metadata={
            "processed": MetadataValue.int(len(processed)),
            "skipped_no_text": MetadataValue.int(
                skipped_no_text
            ),
            "skipped_duplicate": MetadataValue.int(
                skipped_duplicate
            ),
            "per_source": MetadataValue.json(sources),
        },
    )