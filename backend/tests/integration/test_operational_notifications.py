import pytest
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
    notifications.notify_operational_failure(
        "backup",
        "Environment: production\nMode: daily\nStep: dump\nError: CommandError",
    )

    assert telegram == [
        {
            "text": (
                "Operational failure: backup\n"
                "Environment: production\nMode: daily\nStep: dump\nError: CommandError"
            ),
            "token": "token-123",
            "chat_id": "chat-456",
        }
    ]


@override_settings(**ALERT_SETTINGS)
def test_other_operational_failures_use_the_same_notifier(telegram):
    notifications.notify_operational_failure("restore test", "row count mismatch")

    assert "Operational failure: restore test" in telegram[0]["text"]
    assert "row count mismatch" in telegram[0]["text"]


@override_settings(TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID="")
def test_missing_telegram_configuration_fails_loudly(telegram):
    with pytest.raises(notifications.NotificationError, match="TELEGRAM_BOT_TOKEN"):
        notifications.notify_operational_failure("backup", "failed")

    assert telegram == []
