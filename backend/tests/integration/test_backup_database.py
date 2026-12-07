from datetime import UTC, datetime, timedelta
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.shared import notifications
from apps.shared import tasks as shared_tasks
from apps.shared.management.commands import backup_database as backups

NOW = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)


class FakeS3:
    def __init__(self):
        self.uploads = []

    def upload_file(self, filename, bucket, key):
        path = Path(filename)
        self.uploads.append(
            {
                "bucket": bucket,
                "key": key,
                "path": path,
                "content": path.read_bytes(),
                "siblings": sorted(item.name for item in path.parent.iterdir()),
            }
        )


class FakePipeline:
    def __init__(self):
        self.events = []
        self.client = FakeS3()
        self.commands = []

    def run_command(self, command, *, environment=None):
        self.commands.append(list(command))
        self.events.append(("run", command[0]))
        if command[0] == "pg_dump":
            output = Path(command[command.index("--file") + 1])
            output.write_bytes(b"PLAINTEXT DATABASE")
        elif command[0] == "pg_dumpall":
            output = Path(command[command.index("--file") + 1])
            output.write_bytes(b"PLAINTEXT GLOBALS")
        elif command[0] == "age":
            destination = Path(command[command.index("--output") + 1])
            destination.write_bytes(b"AGE CIPHERTEXT")

    def upload_file(self, client, bucket, key, path):
        self.events.append(("upload", key))
        client.upload_file(path, bucket, key)


@pytest.fixture
def configured(settings):
    settings.R2_BACKUP_BUCKET_NAME = "berlek-backups-test"
    settings.R2_BACKUP_ACCESS_KEY_ID = "backup-access-key"
    settings.R2_BACKUP_SECRET_ACCESS_KEY = "backup-secret-key"
    settings.BACKUP_AGE_RECIPIENT = "age1testrecipient"
    settings.BACKUP_ENVIRONMENT = "production"
    settings.APP_VERSION = "1.2.3"
    settings.R2_REGION_NAME = "auto"
    settings.R2_ENDPOINT_URL = "https://r2.example.com"
    settings.R2_ACCESS_KEY_ID = "media-access-key"
    settings.R2_SECRET_ACCESS_KEY = "media-secret-key"


@pytest.fixture
def pipeline(monkeypatch):
    fake = FakePipeline()
    monkeypatch.setattr(backups, "current_time", lambda: NOW)
    monkeypatch.setattr(backups, "run_command", fake.run_command)
    monkeypatch.setattr(backups, "create_s3_client", lambda: fake.client)
    monkeypatch.setattr(backups, "upload_file", fake.upload_file)
    return fake


def run_command(*args, **kwargs):
    output = StringIO()
    call_command("backup_database", *args, stdout=output, **kwargs)
    return output.getvalue()


def keys(fake, prefix):
    return [upload["key"] for upload in fake.client.uploads if upload["key"].startswith(prefix)]


def test_first_day_writes_daily_and_monthly_with_timestamp_and_version(configured, pipeline):
    run_command()

    assert keys(pipeline, "daily/")
    assert keys(pipeline, "monthly/")
    assert {upload["key"].split("/", 1)[0] for upload in pipeline.client.uploads} == {
        "daily",
        "monthly",
    }
    for upload in pipeline.client.uploads:
        assert "20261201T093000Z" in upload["key"]
        assert "1.2.3" in upload["key"]
        assert upload["key"].endswith((".dump.age", ".sql.age"))
        assert upload["bucket"] == "berlek-backups-test"


def test_a_normal_day_writes_only_daily(configured, pipeline, monkeypatch):
    monkeypatch.setattr(backups, "current_time", lambda: NOW + timedelta(days=1))

    run_command()

    assert keys(pipeline, "daily/")
    assert keys(pipeline, "monthly/") == []


def test_predeploy_mode_writes_only_the_predeploy_prefix(configured, pipeline):
    run_command(mode="predeploy")

    assert keys(pipeline, "predeploy/")
    assert keys(pipeline, "daily/") == []
    assert keys(pipeline, "monthly/") == []


def test_staging_writes_only_daily_even_on_the_first_day(configured, pipeline, settings):
    settings.BACKUP_ENVIRONMENT = "staging"

    run_command()

    assert keys(pipeline, "daily/")
    assert keys(pipeline, "monthly/") == []
    assert keys(pipeline, "predeploy/") == []


def test_staging_rejects_predeploy_backups(configured, pipeline, settings):
    settings.BACKUP_ENVIRONMENT = "staging"

    with pytest.raises(CommandError, match="Staging writes only daily"):
        run_command(mode="predeploy")

    assert pipeline.client.uploads == []


def test_it_encrypts_before_uploading_and_never_uploads_plaintext(configured, pipeline):
    run_command()

    assert [event for event in pipeline.events if event[0] == "run"].count(("run", "age")) == 2
    assert all(upload["path"].suffix == ".age" for upload in pipeline.client.uploads)
    assert all(
        upload["content"].startswith(b"AGE CIPHERTEXT") for upload in pipeline.client.uploads
    )
    assert not any(b"PLAINTEXT" in upload["content"] for upload in pipeline.client.uploads)
    for upload in pipeline.client.uploads:
        assert "database.dump" not in upload["siblings"]
        assert "globals.sql" not in upload["siblings"]
    assert all(
        "--recipient" in command and "age1testrecipient" in command
        for command in pipeline.commands
        if command[0] == "age"
    )

    first_upload = next(
        index for index, event in enumerate(pipeline.events) if event[0] == "upload"
    )
    last_encrypt = max(
        index for index, event in enumerate(pipeline.events) if event == ("run", "age")
    )
    assert last_encrypt < first_upload


def test_dumps_use_pg_dump_and_pg_dumpall(configured, pipeline):
    run_command()

    assert any(command[0] == "pg_dump" and "-Fc" in command for command in pipeline.commands)
    assert any(
        command[0] == "pg_dumpall" and "--globals-only" in command for command in pipeline.commands
    )


def test_pg_dumpall_gets_the_database_as_the_default_database_not_a_connection_string(
    configured, pipeline, settings, monkeypatch
):
    monkeypatch.setitem(settings.DATABASES["default"], "NAME", "berlek")
    monkeypatch.setitem(settings.DATABASES["default"], "HOST", "db.internal")
    monkeypatch.setitem(settings.DATABASES["default"], "PORT", "5432")
    monkeypatch.setitem(settings.DATABASES["default"], "USER", "berlek")

    run_command()

    dump = next(command for command in pipeline.commands if command[0] == "pg_dump")
    globals_dump = next(command for command in pipeline.commands if command[0] == "pg_dumpall")

    assert dump[dump.index("--dbname") + 1] == "berlek"
    assert "--dbname" not in globals_dump
    assert globals_dump[globals_dump.index("--database") + 1] == "berlek"
    assert globals_dump[globals_dump.index("--host") + 1] == "db.internal"
    assert globals_dump[globals_dump.index("--username") + 1] == "berlek"


def test_backup_client_uses_the_dedicated_backup_credentials(configured, monkeypatch):
    captured = {}

    def fake_client(service, **kwargs):
        captured["service"] = service
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(backups.boto3, "client", fake_client)

    backups.create_s3_client()

    assert captured["service"] == "s3"
    assert captured["aws_access_key_id"] == "backup-access-key"
    assert captured["aws_secret_access_key"] == "backup-secret-key"
    assert captured["endpoint_url"] == "https://r2.example.com"


def test_missing_bucket_recipient_or_credentials_fails_loudly(configured, pipeline, settings):
    settings.R2_BACKUP_BUCKET_NAME = ""

    with pytest.raises(CommandError, match="R2_BACKUP_BUCKET_NAME"):
        run_command()

    settings.R2_BACKUP_BUCKET_NAME = "berlek-backups-test"
    settings.BACKUP_AGE_RECIPIENT = ""

    with pytest.raises(CommandError, match="BACKUP_AGE_RECIPIENT"):
        run_command()

    settings.BACKUP_AGE_RECIPIENT = "age1testrecipient"
    settings.R2_BACKUP_ACCESS_KEY_ID = ""

    with pytest.raises(CommandError, match="R2_BACKUP_ACCESS_KEY_ID"):
        run_command()

    assert pipeline.client.uploads == []


def test_missing_environment_fails_loudly(configured, pipeline, settings):
    settings.BACKUP_ENVIRONMENT = ""

    with pytest.raises(CommandError, match="BACKUP_ENVIRONMENT"):
        run_command()

    assert pipeline.client.uploads == []


@pytest.mark.parametrize("environment", ["somewhere", "prod", "stage"])
def test_unknown_or_aliased_environment_fails_loudly(configured, pipeline, settings, environment):
    settings.BACKUP_ENVIRONMENT = environment

    with pytest.raises(CommandError, match="BACKUP_ENVIRONMENT"):
        run_command()

    assert pipeline.client.uploads == []


@pytest.fixture
def telegram(monkeypatch):
    sent = []

    def fake_post(text, *, token, chat_id, opener=None):
        sent.append(text)

    monkeypatch.setattr(notifications, "post_to_telegram", fake_post)
    return sent


@override_settings(TELEGRAM_BOT_TOKEN="token-123", TELEGRAM_CHAT_ID="chat-456")
def test_a_failed_dump_posts_the_environment_and_mode_to_telegram(
    configured, pipeline, telegram, monkeypatch
):
    def failing_run(command, *, environment=None):
        raise CommandError("Command failed with exit code 1: age --recipient age1secret")

    monkeypatch.setattr(backups, "run_command", failing_run)

    with pytest.raises(CommandError):
        run_command()

    assert len(telegram) == 1
    alert = telegram[0]
    assert "Environment: production" in alert
    assert "Mode: daily" in alert
    assert "Step: dump" in alert
    assert "age1secret" not in alert
    assert "https://" not in alert


def test_the_daily_backup_task_pings_the_heartbeat_after_every_upload(
    configured, pipeline, monkeypatch, settings
):
    settings.BETTER_STACK_BACKUP_HEARTBEAT_URL = "https://uptime.example/backup"
    monkeypatch.setattr(
        shared_tasks,
        "ping_heartbeat",
        lambda url: pipeline.events.append(("ping", url)),
    )

    shared_tasks.backup_database.run()

    assert pipeline.events[-1] == ("ping", "https://uptime.example/backup")
    assert any(event[0] == "upload" for event in pipeline.events[:-1])


@override_settings(TELEGRAM_BOT_TOKEN="token-123", TELEGRAM_CHAT_ID="chat-456")
def test_a_failed_daily_backup_alerts_telegram_without_pinging_and_fails(
    configured, pipeline, telegram, monkeypatch, settings
):
    settings.BETTER_STACK_BACKUP_HEARTBEAT_URL = "https://uptime.example/backup"
    pings = []
    monkeypatch.setattr(shared_tasks, "ping_heartbeat", lambda url: pings.append(url))

    def failing_upload(client, bucket, key, path):
        raise OSError("upload failed")

    monkeypatch.setattr(backups, "upload_file", failing_upload)

    with pytest.raises(OSError):
        shared_tasks.backup_database.run()

    assert pings == []
    assert len(telegram) == 1
    assert "Mode: daily" in telegram[0]
    assert "Step: upload" in telegram[0]


def test_a_predeploy_backup_never_pings_the_daily_heartbeat(
    configured, pipeline, monkeypatch, settings
):
    settings.BETTER_STACK_BACKUP_HEARTBEAT_URL = "https://uptime.example/backup"
    pings = []
    monkeypatch.setattr(shared_tasks, "ping_heartbeat", lambda url: pings.append(url))

    shared_tasks.backup_database.run(mode="predeploy")

    assert pings == []
    assert keys(pipeline, "predeploy/")
