"""Collect from Telegram Direct Telethon"""
import asyncio
import os
from datetime import datetime, timedelta
from typing import List, Dict, Any

from dagster import (
    asset,
    AssetExecutionContext,
    MetadataValue,
    Output,
)
from dotenv import load_dotenv
from telethon import TelegramClient


@asset(
    group_name="01_ingestion",
    description="Collect raw messages from Telegram channels",
    compute_kind="Telethon",
)
def raw_telegram_messages(
    context: AssetExecutionContext,
) -> Output[List[Dict[str, Any]]]:

    load_dotenv()

    api_id = int(os.getenv("TELEGRAM_API_ID"))
    api_hash = os.getenv("TELEGRAM_API_HASH")
    session = os.getenv("TELEGRAM_SESSION", "telegram_session")
    channels_str = os.getenv("TELEGRAM_CHANNELS", "")

    # Parse channels
    channels = []
    for ch in channels_str.split(","):
        if ":" in ch:
            name, username = ch.split(":", 1)
            channels.append({
                "name": name.strip(),
                "username": username.strip(),
            })

    context.log.info(f"Channels to collect: {len(channels)}")

    async def collect():
        client = TelegramClient(session, api_id, api_hash)
        await client.start()

        all_messages = []
        since = datetime.utcnow() - timedelta(hours=48)
        context.log.info(f"Collecting messages since: {since}")

        per_source = {}

        for ch in channels:
            try:
                context.log.info(
                    f"Collecting from {ch['name']} (@{ch['username']})..."
                )

                entity = await client.get_entity(ch["username"])
                messages = await client.get_messages(entity, limit=200)

                count = 0
                for msg in messages:
                    msg_date = (
                        msg.date.replace(tzinfo=None)
                        if msg.date
                        else None
                    )

                    # Skip old messages
                    if msg_date and msg_date < since:
                        continue

                    if msg.text and msg.text.strip():
                        all_messages.append({
                            "id": f"{ch['username']}_{msg.id}",
                            "channel_name": ch["name"],
                            "channel_username": ch["username"],
                            "message_id": msg.id,
                            "text": msg.text,
                            "date": (
                                msg.date.isoformat()
                                if msg.date
                                else datetime.utcnow().isoformat()
                            ),
                            "source": ch["username"],
                        })
                        count += 1

                per_source[ch["name"]] = count
                context.log.info(f"  {ch['name']}: {count} new messages")

                # Delay to avoid rate limiting
                await asyncio.sleep(2)

            except Exception as e:
                context.log.warning(f"  {ch['name']} failed: {e}")
                per_source[ch["name"]] = 0

        await client.disconnect()
        return all_messages, per_source

    messages, per_source = asyncio.run(collect())

    context.log.info(f"Total new messages: {len(messages)}")

    return Output(
        value=messages,
        metadata={
            "total": MetadataValue.int(len(messages)),
            "per_source": MetadataValue.json(per_source),
            "collected_at": MetadataValue.text(
                datetime.utcnow().isoformat()
            ),
        },
    )