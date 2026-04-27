import logging
import os
import urllib.request
import urllib.parse
from logging.handlers import RotatingFileHandler
from pathlib import Path

from core.constants import BASE_DIR

_CONFIGURED: set[str] = set()


class TelegramLogHandler(logging.Handler):
    """Sends log records to a Telegram chat via the Bot API.

    Requires TELEGRAM_BOT_TOKEN and TELEGRAM_LOG_CHAT_ID env vars.
    Silently does nothing if either is missing.
    """

    API_TEMPLATE = "https://api.telegram.org/bot{token}/sendMessage"
    MAX_MESSAGE_LEN = 4000

    def __init__(self) -> None:
        super().__init__()
        self.token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = os.getenv("TELEGRAM_LOG_CHAT_ID", "")
        self.enabled = bool(self.token and self.chat_id)

    def emit(self, record: logging.LogRecord) -> None:
        if not self.enabled:
            return
        try:
            text = self.format(record)[: self.MAX_MESSAGE_LEN]
            data = urllib.parse.urlencode(
                {"chat_id": self.chat_id, "text": text}
            ).encode()
            url = self.API_TEMPLATE.format(token=self.token)
            req = urllib.request.Request(url, data=data, method="POST")
            urllib.request.urlopen(req, timeout=10)
        except Exception:
            self.handleError(record)


def setup_logging(name: str) -> logging.Logger:
    """Configure logging for an entry-point identified by *name*.

    Sets up three handlers on the root logger (idempotent per *name*):
      - Console  (INFO+)  — stdout, for systemd journal / interactive use
      - File     (DEBUG+) — rotating file under ``logs/<name>.log``
      - Telegram (ERROR+) — sends to Telegram chat via Bot API

    Returns the root logger for convenience.
    """
    if name in _CONFIGURED:
        return logging.getLogger()

    log_dir = Path(os.getenv("LOG_DIR", str(BASE_DIR / "logs")))
    log_dir.mkdir(parents=True, exist_ok=True)

    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    formatter = logging.Formatter(fmt)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(formatter)
    root.addHandler(console)

    file_handler = RotatingFileHandler(
        log_dir / f"{name}.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    tg = TelegramLogHandler()
    tg.setLevel(logging.ERROR)
    tg.setFormatter(formatter)
    root.addHandler(tg)

    _CONFIGURED.add(name)
    return root


def notify_telegram(message: str) -> None:
    """Send a plain-text message to the configured Telegram chat.

    Use this for explicit notifications (e.g. job summaries) rather than
    log-level alerts.  Silently does nothing if bot credentials are missing.
    """
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.getenv("TELEGRAM_LOG_CHAT_ID", "")
    if not token or not chat_id:
        return
    try:
        data = urllib.parse.urlencode(
            {"chat_id": chat_id, "text": message[:4000]}
        ).encode()
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        req = urllib.request.Request(url, data=data, method="POST")
        urllib.request.urlopen(req, timeout=10)
    except Exception:
        logging.getLogger(__name__).debug(
            "Failed to send Telegram notification", exc_info=True
        )
