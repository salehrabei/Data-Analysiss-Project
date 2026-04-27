import asyncio
from telethon import TelegramClient
from dotenv import load_dotenv
import os

load_dotenv()

api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")
session = os.getenv("TELEGRAM_SESSION", "telegram_session")

async def test():
    client = TelegramClient(session, api_id, api_hash)
    await client.start()
    
    entity = await client.get_entity("AjaNews")
    messages = await client.get_messages(entity, limit=5)
    
    print(f"Got {len(messages)} messages")
    for msg in messages:
        text = str(msg.text or "")[:60]
        print(f"Date: {msg.date}")
        print(f"Text: {text}")
        print("---")
    
    await client.disconnect()

asyncio.run(test())