import json
from datetime import UTC, datetime, timedelta
from io import StringIO
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.health.management.commands import check_system_resources as alerts
from apps.health.models import ResourceAlertState
from apps.shared import notifications
from apps.shared.heartbeat import ping_heartbeat
from apps.shared.notifications import NotificationError

pytestmark = pytest.mark.django_db

ALERT_SETTINGS = {
    "TELEGRAM_BOT_TOKEN": "token-123",
    "TELEGRAM_CHAT_ID": "chat-456",
    "ALERT_DISK_THRESHOLD_PERCENT": 80.0,
    "ALERT_MEMORY_THRESHOLD_PERCENT": 90.0,
}
SENTRY_DSN = "https://public@example.com/1"
RESOURCES_HEARTBEAT_URL = "https://uptime.example/api/v1/heartbeat/resources-secret"


@pytest.fixture
def usage(monkeypatch):
    def configure(*, disk, memory):
        monkeypatch.setattr(alerts, "disk_usage_percent", lambda: disk)
        monkeypatch.setattr(alerts, "memory_usage_percent", lambda: memory)

    return configure


@pytest.fixture
def telegram(monkeypatch):
    sent = []

    def fake_post(text, *, token, chat_id):
        sent.append({"text": text, "token": token, "chat_id": chat_id})

    monkeypatch.setattr(alerts, "post_to_telegram", fake_post)
    return sent


def run_command():
    stdout = StringIO()
    call_command("check_system_resources", stdout=stdout)
    return stdout.getvalue()


@pytest.mark.parametrize(
    ("disk", "memory", "expected"),
    [
        (79.9, 89.9, False),
        (80.0, 90.0, False),
        (80.1, 90.0, True),
        (80.0, 90.1, True),
    ],
)
@override_settings(**ALERT_SETTINGS)
def test_it_alerts_only_above_each_threshold(usage, telegram, disk, memory, expected):
    usage(disk=disk, memory=memory)

    run_command()

    assert bool(telegram) is expected


@override_settings(**ALERT_SETTINGS)
def test_a_crossed_boundary_sends_one_message_for_both_resources(usage, telegram):
    usage(disk=85.0, memory=95.0)

    run_command()

    assert len(telegram) == 1
    message = telegram[0]["text"]
    assert "- disk: 85.0% used (threshold 80%)" in message
    assert "- memory: 95.0% used (threshold 90%)" in message


@override_settings(**ALERT_SETTINGS)
def test_below_the_thresholds_is_silent(usage, telegram):
    usage(disk=10.0, memory=20.0)

    output = run_command()

    assert telegram == []
    assert output == ""


@override_settings(
    **{
        **ALERT_SETTINGS,
        "ALERT_DISK_THRESHOLD_PERCENT": 70.0,
        "ALERT_MEMORY_THRESHOLD_PERCENT": 60.0,
    }
)
def test_thresholds_are_configurable_and_the_message_uses_them(usage, telegram):
    usage(disk=75.0, memory=65.0)

    run_command()

    assert len(telegram) == 1
    message = telegram[0]["text"]
    assert "threshold 70%" in message
    assert "threshold 60%" in message


@override_settings(**ALERT_SETTINGS)
def test_command_flags_override_the_configured_thresholds(usage, telegram):
    usage(disk=95.0, memory=95.0)

    call_command(
        "check_system_resources",
        disk_threshold=96,
        memory_threshold=96,
        stdout=StringIO(),
    )

    assert telegram == []


@override_settings(
    **{
        **ALERT_SETTINGS,
        "TELEGRAM_BOT_TOKEN": "",
        "TELEGRAM_CHAT_ID": "",
    }
)
def test_a_crossed_threshold_without_telegram_configuration_fails_loudly(usage, telegram):
    usage(disk=81.0, memory=50.0)

    with pytest.raises(CommandError, match="TELEGRAM_BOT_TOKEN"):
        run_command()

    assert telegram == []
    assert not ResourceAlertState.objects.exists()


@override_settings(
    **{
        **ALERT_SETTINGS,
        "TELEGRAM_BOT_TOKEN": "",
        "TELEGRAM_CHAT_ID": "",
    }
)
def test_missing_telegram_configuration_is_irrelevant_below_the_thresholds(usage, telegram):
    usage(disk=80.0, memory=90.0)

    run_command()

    assert telegram == []


def test_memory_usage_counts_only_unavailable_memory(tmp_path):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:       1000 kB\nMemAvailable:    250 kB\n", encoding="utf-8")

    assert alerts.memory_usage_percent(meminfo) == 75.0


class FakeResponse:
    def read(self):
        return b"{}"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, error=None):
        self.error = error
        self.request = None
        self.timeout = None

    def __call__(self, request, timeout):
        self.request = request
        self.timeout = timeout
        if self.error is not None:
            raise self.error
        return FakeResponse()


def test_the_telegram_post_uses_the_configured_bot_and_chat():
    opener = FakeOpener()

    alerts.post_to_telegram("hello", token="bot-token", chat_id="chat-id", opener=opener)

    assert opener.request.full_url == "https://api.telegram.org/botbot-token/sendMessage"
    assert opener.timeout == 10
    assert json.loads(opener.request.data) == {"chat_id": "chat-id", "text": "hello"}


@pytest.fixture
def clock(monkeypatch):
    now = {"value": datetime(2026, 1, 1, 12, 0, tzinfo=UTC)}
    monkeypatch.setattr(alerts, "current_time", lambda: now["value"])

    def advance(**kwargs):
        now["value"] += timedelta(**kwargs)

    state = SimpleNamespace(advance=advance)
    state.now = lambda: now["value"]
    return state


@override_settings(**ALERT_SETTINGS)
def test_crossing_the_threshold_posts_one_alert(usage, telegram, clock):
    usage(disk=85.0, memory=50.0)

    run_command()

    assert len(telegram) == 1
    assert telegram[0]["text"] == ("VPS resource alert\n- disk: 85.0% used (threshold 80%)")
    state = ResourceAlertState.objects.get(resource="disk")
    assert state.above_since == clock.now()
    assert state.last_notified_at == clock.now()


@override_settings(**ALERT_SETTINGS)
def test_staying_above_the_threshold_posts_nothing_more(usage, telegram, clock):
    usage(disk=85.0, memory=50.0)

    run_command()
    clock.advance(hours=5)
    run_command()

    assert len(telegram) == 1


@override_settings(**ALERT_SETTINGS)
def test_staying_above_six_hours_posts_a_reminder_with_duration_and_value(usage, telegram, clock):
    usage(disk=85.0, memory=50.0)
    run_command()

    clock.advance(hours=6)
    run_command()

    assert len(telegram) == 2
    message = telegram[1]["text"]
    assert "VPS resource reminder" in message
    assert "- disk: 85.0% used (threshold 80%)" in message
    assert "above threshold for 6h 0m" in message
    assert ResourceAlertState.objects.get(resource="disk").last_notified_at == clock.now()


@override_settings(**ALERT_SETTINGS)
def test_reminders_do_not_repeat_before_the_interval_passes(usage, telegram, clock):
    usage(disk=85.0, memory=50.0)
    run_command()
    clock.advance(hours=6)
    run_command()

    clock.advance(hours=5, minutes=59)
    run_command()

    assert len(telegram) == 2


@override_settings(**{**ALERT_SETTINGS, "ALERT_REMINDER_INTERVAL_HOURS": 1.0})
def test_the_reminder_interval_is_configurable(usage, telegram, clock):
    usage(disk=85.0, memory=50.0)
    run_command()

    clock.advance(hours=1)
    run_command()

    assert len(telegram) == 2
    assert "VPS resource reminder" in telegram[1]["text"]


@override_settings(**ALERT_SETTINGS)
def test_recovering_posts_one_message_with_duration_and_clears_state(usage, telegram, clock):
    usage(disk=85.0, memory=50.0)
    run_command()
    clock.advance(hours=2, minutes=30)

    usage(disk=50.0, memory=50.0)
    run_command()
    run_command()

    assert len(telegram) == 2
    message = telegram[1]["text"]
    assert "VPS resource recovery" in message
    assert "- disk: 50.0% used (threshold 80%)" in message
    assert "recovered after 2h 30m" in message
    assert not ResourceAlertState.objects.filter(resource="disk").exists()


@override_settings(**ALERT_SETTINGS)
def test_crossing_again_posts_a_new_alert(usage, telegram, clock):
    usage(disk=85.0, memory=50.0)
    run_command()
    usage(disk=50.0, memory=50.0)
    run_command()
    clock.advance(hours=1)

    usage(disk=82.0, memory=50.0)
    run_command()

    assert len(telegram) == 3
    assert "VPS resource alert" in telegram[2]["text"]
    assert "- disk: 82.0% used (threshold 80%)" in telegram[2]["text"]
    assert ResourceAlertState.objects.get(resource="disk").above_since == clock.now()


@override_settings(**ALERT_SETTINGS)
def test_a_failed_post_is_not_recorded_and_is_retried_next_run(usage, monkeypatch, clock):
    usage(disk=85.0, memory=50.0)
    sent = []
    failing = {"value": True}

    def fake_post(text, *, token, chat_id):
        if failing["value"]:
            raise NotificationError("telegram down")
        sent.append(text)

    monkeypatch.setattr(alerts, "post_to_telegram", fake_post)

    with pytest.raises(CommandError, match="telegram down"):
        run_command()
    assert sent == []
    assert not ResourceAlertState.objects.exists()

    failing["value"] = False
    run_command()

    assert len(sent) == 1
    assert "VPS resource alert" in sent[0]
    assert ResourceAlertState.objects.filter(resource="disk").exists()


@override_settings(**ALERT_SETTINGS)
def test_disk_and_memory_are_tracked_separately(usage, telegram, clock):
    usage(disk=85.0, memory=95.0)
    run_command()
    assert len(telegram) == 1

    usage(disk=85.0, memory=50.0)
    clock.advance(hours=1)
    run_command()

    assert len(telegram) == 2
    assert "VPS resource recovery" in telegram[1]["text"]
    assert "memory" in telegram[1]["text"]
    assert "disk" not in telegram[1]["text"]
    assert ResourceAlertState.objects.filter(resource="disk").exists()
    assert not ResourceAlertState.objects.filter(resource="memory").exists()

    clock.advance(hours=5)
    usage(disk=85.0, memory=50.0)
    run_command()

    assert len(telegram) == 3
    assert "VPS resource reminder" in telegram[2]["text"]
    assert "disk" in telegram[2]["text"]
    assert "memory" not in telegram[2]["text"]


class FakeSentry:
    def __init__(self):
        self.messages = []

    def capture_message(self, message, *, level):
        self.messages.append({"message": message, "level": level})


@pytest.fixture
def sentry(monkeypatch):
    fake = FakeSentry()
    monkeypatch.setattr(alerts, "sentry_sdk", fake)
    return fake


@pytest.fixture
def heartbeat(monkeypatch):
    opener = FakeOpener()
    monkeypatch.setattr(alerts, "ping_heartbeat", lambda url: ping_heartbeat(url, opener=opener))
    return opener


@pytest.fixture
def failing_telegram(monkeypatch):
    def failing_post(text, *, token, chat_id):
        notifications.post_to_telegram(
            text,
            token=token,
            chat_id=chat_id,
            opener=FakeOpener(error=OSError(f"telegram rejected {token}")),
        )

    monkeypatch.setattr(alerts, "post_to_telegram", failing_post)


@override_settings(
    **{
        **ALERT_SETTINGS,
        "SENTRY_DSN": SENTRY_DSN,
        "BETTER_STACK_RESOURCES_HEARTBEAT_URL": RESOURCES_HEARTBEAT_URL,
    }
)
def test_a_failed_telegram_post_is_reported_to_sentry_without_the_token(
    usage, sentry, heartbeat, failing_telegram
):
    usage(disk=81.0, memory=50.0)

    with pytest.raises(CommandError, match="Telegram notification failed"):
        run_command()

    assert len(sentry.messages) == 1
    captured = sentry.messages[0]
    assert captured["level"] == "error"
    assert "Telegram notification failed" in captured["message"]
    assert "token-123" not in captured["message"]
    assert "[REDACTED]" in captured["message"]
    assert heartbeat.request is None


@override_settings(
    **{
        **ALERT_SETTINGS,
        "TELEGRAM_BOT_TOKEN": "",
        "TELEGRAM_CHAT_ID": "",
        "SENTRY_DSN": SENTRY_DSN,
        "BETTER_STACK_RESOURCES_HEARTBEAT_URL": RESOURCES_HEARTBEAT_URL,
    }
)
def test_missing_telegram_settings_are_reported_to_sentry(usage, sentry, heartbeat):
    usage(disk=81.0, memory=50.0)

    with pytest.raises(CommandError, match="TELEGRAM_BOT_TOKEN"):
        run_command()

    assert len(sentry.messages) == 1
    captured = sentry.messages[0]
    assert captured["level"] == "error"
    assert "TELEGRAM_BOT_TOKEN" in captured["message"]
    assert heartbeat.request is None


@override_settings(
    **{
        **ALERT_SETTINGS,
        "SENTRY_DSN": SENTRY_DSN,
        "BETTER_STACK_RESOURCES_HEARTBEAT_URL": RESOURCES_HEARTBEAT_URL,
    }
)
def test_a_successful_run_pings_the_resources_heartbeat(usage, sentry, heartbeat):
    usage(disk=10.0, memory=20.0)

    run_command()

    assert heartbeat.request.full_url == RESOURCES_HEARTBEAT_URL
    assert heartbeat.request.method == "GET"
    assert sentry.messages == []


@override_settings(
    **{
        **ALERT_SETTINGS,
        "BETTER_STACK_RESOURCES_HEARTBEAT_URL": RESOURCES_HEARTBEAT_URL,
    }
)
def test_a_successful_alert_pings_the_resources_heartbeat(usage, telegram, heartbeat):
    usage(disk=81.0, memory=50.0)

    run_command()

    assert len(telegram) == 1
    assert heartbeat.request.full_url == RESOURCES_HEARTBEAT_URL


@override_settings(
    **{
        **ALERT_SETTINGS,
        "BETTER_STACK_RESOURCES_HEARTBEAT_URL": RESOURCES_HEARTBEAT_URL,
    }
)
def test_a_run_with_no_message_due_still_pings_the_heartbeat(usage, telegram, heartbeat, clock):
    usage(disk=85.0, memory=50.0)
    run_command()
    heartbeat.request = None
    clock.advance(hours=1)

    run_command()

    assert len(telegram) == 1
    assert heartbeat.request.full_url == RESOURCES_HEARTBEAT_URL


@override_settings(
    **{
        **ALERT_SETTINGS,
        "SENTRY_DSN": "",
        "BETTER_STACK_RESOURCES_HEARTBEAT_URL": "",
    }
)
def test_without_sentry_or_a_heartbeat_url_a_failure_sends_nothing(
    usage, sentry, heartbeat, failing_telegram
):
    usage(disk=81.0, memory=50.0)

    with pytest.raises(CommandError):
        run_command()

    assert sentry.messages == []
    assert heartbeat.request is None
