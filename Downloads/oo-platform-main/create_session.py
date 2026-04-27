"""
Run this ONCE to authenticate with Telegram.
Creates a session file that Dagster will use.
"""
import os
import asyncio
from dotenv import load_dotenv
from telethon import TelegramClient

load_dotenv()

api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")
session_name = os.getenv("TELEGRAM_SESSION", "telegram_session")

print("=" * 50)
print("🔐 Telegram Authentication")
print("=" * 50)
print(f"API ID: {api_id}")
print(f"Session: {session_name}")
print("=" * 50)


async def main():
    client = TelegramClient(session_name, api_id, api_hash)

    await client.connect()

    if not await client.is_user_authorized():
        print("\nEnter your phone number (with country code):")
        print("   Example: +201234567890")
        phone = input("\n   Phone: ")

        await client.send_code_request(phone)

        print("\nCheck Telegram — you got a verification code!")
        code = input("   Code: ")

        try:
            await client.sign_in(phone, code)
        except Exception:
            print("\n2FA Password required:")
            password = input("   Password: ")
            await client.sign_in(password=password)

    me = await client.get_me()
    print(f"\nLogged in as: {me.first_name} ({me.phone})")
    print(f"Session saved: {session_name}.session")

    # Test: try to access one channel
    print("\nTesting channel access...")
    try:
        channel = await client.get_entity("AjaNews")
        print(f"Can access: {channel.title}")
    except Exception as e:
        print(f"Channel test: {e}")

    await client.disconnect()
    print("\nDone! Now run 'dagster dev' and it will work!")


asyncio.run(main())