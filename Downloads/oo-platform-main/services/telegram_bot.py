"""Telegram bot service.

Usage:
    python -m services.telegram_bot
"""

import logging

from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


if __name__ == "__main__":
    logger.info("Telegram bot — not yet implemented")
