"""Telegram notifications for operational failures (ADR-0037)."""

import json
import urllib.request

from django.conf import settings

TELEGRAM_SEND_URL = "https://api.telegram.org/bot{token}/sendMessage"


class NotificationError(RuntimeError):
    """Raised when a Telegram notification cannot be sent."""


def post_to_telegram(text, *, token, chat_id, opener=urllib.request.urlopen):
    body = json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8")
    request = urllib.request.Request(
        TELEGRAM_SEND_URL.format(token=token),
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener(request, timeout=10) as response:
            response.read()
    except OSError as error:
        raise NotificationError(f"Telegram notification failed: {error}") from error


def notify_operators(text, *, token=None, chat_id=None, opener=urllib.request.urlopen):
    """Post ``text`` to the configured Telegram bot and chat."""
    token = settings.TELEGRAM_BOT_TOKEN if token is None else token
    chat_id = settings.TELEGRAM_CHAT_ID if chat_id is None else chat_id
    if not token or not chat_id:
        raise NotificationError(
            "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set to send notifications."
        )
    post_to_telegram(text, token=token, chat_id=chat_id, opener=opener)


def notify_operational_failure(event, detail, *, opener=urllib.request.urlopen):
    """Post one operational failure to Telegram; callers never include secrets."""
    notify_operators(f"Operational failure: {event}\n{detail}", opener=opener)
