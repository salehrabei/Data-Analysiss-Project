# test_telegram.py
"""Test Telegram connection independently"""
import os
import asyncio
from dotenv import load_dotenv
from telethon import TelegramClient

load_dotenv()

api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

session_name = "telegram_session"

channels = [
    "AjaNews",
    "alarabiyaBr",
    "AlarabyTvBrk",
    "alhadath_brk",
]


async def main():
    print("=" * 50)
    print("Testing Telegram Connection")
    print("=" * 50)

    client = TelegramClient(session_name, api_id, api_hash)
    await client.connect()

    # Check auth
    if not await client.is_user_authorized():
        print("NOT AUTHORIZED — run create_session.py first!")
        await client.disconnect()
        return

    me = await client.get_me()
    print(f"Logged in as: {me.first_name}\n")

    # Test each channel
    for channel in channels:
        print(f"Testing: {channel}")
        try:
            entity = await client.get_entity(channel)
            print(f"Found: {entity.title}")

            messages = await client.get_messages(
                entity, limit=3
            )
            print(f"Got {len(messages)} messages")

            if messages:
                msg = messages[0]
                text = (msg.text or "")[:80]
                print(f"Latest: {text}...")
                print(f"Date: {msg.date}")

        except Exception as e:
            print(f"Error: {e}")

        print()

    await client.disconnect()
    print("Done")


asyncio.run(main())
