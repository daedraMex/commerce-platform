import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.shared import notifications

ALERT_SETTINGS = {
    "TELEGRAM_BOT_TOKEN": "token-123",
    "TELEGRAM_CHAT_ID": "chat-456",
}


@pytest.fixture
def telegram(monkeypatch):
    sent = []

    def fake_post(text, *, token, chat_id, opener=None):
        sent.append({"text": text, "token": token, "chat_id": chat_id})

    monkeypatch.setattr(notifications, "post_to_telegram", fake_post)
    return sent


@override_settings(**ALERT_SETTINGS)
def test_a_backup_failure_posts_to_telegram(telegram):
    call_command(
        "notify_operational_failure",
        event="backup",
        detail="pg_dump exited with status 1",
    )

    assert telegram == [
        {
            "text": "Operational failure: backup\npg_dump exited with status 1",
            "token": "token-123",
            "chat_id": "chat-456",
        }
    ]


@override_settings(**ALERT_SETTINGS)
def test_other_operational_failures_use_the_same_notifier(telegram):
    call_command(
        "notify_operational_failure",
        event="restore test",
        detail="row count mismatch",
    )

    assert "Operational failure: restore test" in telegram[0]["text"]
    assert "row count mismatch" in telegram[0]["text"]


@override_settings(TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="")
def test_missing_telegram_configuration_fails_loudly(telegram):
    with pytest.raises(CommandError, match="TELEGRAM_BOT_TOKEN"):
        call_command("notify_operational_failure", event="backup", detail="failed")

    assert telegram == []
