"""Telegram bot that answers news-related queries via the OO agent."""

import asyncio
import logging
import os

from dotenv import load_dotenv

load_dotenv()

from aiogram import Bot, Dispatcher, Router, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatAction, ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

from agents import Runner, RunConfig, SessionSettings

from oo_agents.telegram_agent.agent import oo_agent
from oo_agents.telegram_agent.middleware import SaveUserMiddleware
from oo_agents.telegram_agent.mongo_session import MongoSession
from oo_agents.telegram_agent.tools import init as init_services

logger = logging.getLogger(__name__)

TELEGRAM_MAX_LENGTH = 4096
MAX_CONCURRENT = 20
MAX_HISTORY_ITEMS = 5

_semaphore = asyncio.Semaphore(MAX_CONCURRENT)
_sessions_collection = None
_users_collection = None

router = Router()


def _get_session(chat_id: int) -> MongoSession:
    return MongoSession(str(chat_id), _sessions_collection)


def _filter_history(history, new_input):
    """Drop function_call_output items from history to save tokens."""
    filtered = [item for item in history if item.get("type") != "function_call_output"]
    return filtered + new_input


@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "Welcome to *OO News Agent* \u2014 your intelligence assistant.\n\n"
        "Ask me anything about the news and I will search, summarise, "
        "and group the latest updates for you.\n\n"
        "Examples:\n"
        "- _What happened in the last 24 hours?_\n"
        "- _Search for news about Trump_\n"
        "- _ما آخر أخبار غزة؟_\n\n"
        "Send any message to get started.",
        parse_mode=ParseMode.MARKDOWN,
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "*Available commands:*\n"
        "/start — Introduction\n"
        "/help — Show this message\n"
        "/clear — Clear conversation history\n\n"
        "Just send a text message with your question and I will "
        "search the news database for you.",
        parse_mode=ParseMode.MARKDOWN,
    )


@router.message(Command("clear"))
async def cmd_clear(message: Message):
    session = _get_session(message.chat.id)
    await session.clear_session()
    await message.answer(
        "Conversation history cleared. Send a new message to start fresh.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def _keep_typing(chat, stop_event: asyncio.Event):
    """Re-send the typing indicator every 4s until stop_event is set."""
    while not stop_event.is_set():
        try:
            await chat.do(ChatAction.TYPING)
        except Exception:
            pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=4.0)
        except asyncio.TimeoutError:
            pass


@router.message(F.text)
async def handle_query(message: Message):
    async with _semaphore:
        stop_typing = asyncio.Event()
        typing_task = asyncio.create_task(_keep_typing(message.chat, stop_typing))

        try:
            session = _get_session(message.chat.id)

            user_doc = _users_collection.find_one(
                {"user_id": message.from_user.id},
                {"first_name": 1, "last_name": 1, "language_code": 1},
            )
            if user_doc:
                name = f"{user_doc.get('first_name', '')} {user_doc.get('last_name', '') or ''}".strip()
                context = f"You are speaking with {name}."
            else:
                name = message.from_user.first_name or "Unknown"
                context = f"You are speaking with {name}."

            input_items = [
                {"role": "developer", "content": context},
                {"role": "user", "content": message.text},
            ]

            result = await Runner.run(
                oo_agent,
                input_items,
                session=session,
                run_config=RunConfig(
                    session_settings=SessionSettings(limit=MAX_HISTORY_ITEMS),
                    session_input_callback=_filter_history,
                ),
            )
            answer = result.final_output or "No answer was generated."
        except Exception:
            logger.exception(
                "Agent error for user %s (chat %s)",
                message.from_user.id,
                message.chat.id,
            )
            answer = (
                "Something went wrong while processing your request. Please try again."
            )
        finally:
            stop_typing.set()
            await typing_task

        for chunk_start in range(0, len(answer), TELEGRAM_MAX_LENGTH):
            chunk = answer[chunk_start : chunk_start + TELEGRAM_MAX_LENGTH]
            try:
                await message.answer(chunk, parse_mode=ParseMode.MARKDOWN)
            except Exception:
                await message.answer(chunk)


@router.message()
async def handle_non_text(message: Message):
    await message.answer("I can only process text messages. Please send a question.")


async def main():
    global _sessions_collection, _users_collection

    token = os.getenv("TELEGRAM_NEWS_BOT_TOKEN")
    if not token:
        raise ValueError("TELEGRAM_NEWS_BOT_TOKEN is not set in .env")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    bot = Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN),
    )
    dp = Dispatcher()
    dp.include_router(router)

    logger.info("Pre-connecting to MongoDB and ChromaDB...")
    init_services()

    from oo_agents.telegram_agent.tools import _mongo

    _sessions_collection = _mongo.db["tg_agent_sessions"]
    _users_collection = _mongo.db["tg_users"]

    router.message.middleware(SaveUserMiddleware(_users_collection))

    logger.info("OO News Bot starting (polling)...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
