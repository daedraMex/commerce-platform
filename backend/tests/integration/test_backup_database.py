from datetime import UTC, datetime, timedelta
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.shared.management.commands import backup_database as backups

NOW = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)


class FakeS3:
    def __init__(self):
        self.uploads = []
        self.objects = {}
        self.deleted = []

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
        self.objects[key] = {
            "LastModified": NOW,
            "content": path.read_bytes(),
        }

    def list_objects_v2(self, Bucket, Prefix, ContinuationToken=None):
        contents = [
            {"Key": key, "LastModified": value["LastModified"]}
            for key, value in self.objects.items()
            if key.startswith(Prefix)
        ]
        return {"Contents": contents, "IsTruncated": False}

    def delete_objects(self, Bucket, Delete):
        for item in Delete["Objects"]:
            self.deleted.append(item["Key"])
            self.objects.pop(item["Key"], None)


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
    settings.BACKUP_AGE_RECIPIENT = "age1testrecipient"
    settings.BACKUP_ENVIRONMENT = "production"
    settings.APP_VERSION = "1.2.3"
    settings.R2_REGION_NAME = "auto"
    settings.R2_ENDPOINT_URL = "https://r2.example.com"
    settings.R2_ACCESS_KEY_ID = "access-key"
    settings.R2_SECRET_ACCESS_KEY = "secret-key"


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


def test_predeploy_flag_is_an_alias_for_the_mode(configured, pipeline):
    run_command(predeploy=True)

    assert keys(pipeline, "predeploy/")
    assert keys(pipeline, "daily/") == []


def test_staging_writes_only_daily_and_prunes_before_seven_days(configured, pipeline, settings):
    settings.BACKUP_ENVIRONMENT = "staging"
    old_key = "daily/20261120T000000Z-1.2.3-database.dump.age"
    recent_key = "daily/20261129T000000Z-1.2.3-database.dump.age"
    monthly_key = "monthly/20261101T000000Z-1.2.3-database.dump.age"
    pipeline.client.objects[old_key] = {
        "LastModified": NOW - timedelta(days=8),
        "content": b"old",
    }
    pipeline.client.objects[recent_key] = {
        "LastModified": NOW - timedelta(days=2),
        "content": b"recent",
    }
    pipeline.client.objects[monthly_key] = {
        "LastModified": NOW - timedelta(days=400),
        "content": b"monthly",
    }

    run_command()

    assert keys(pipeline, "daily/")
    assert keys(pipeline, "monthly/") == []
    assert keys(pipeline, "predeploy/") == []
    assert old_key in pipeline.client.deleted
    assert recent_key in pipeline.client.objects
    assert monthly_key in pipeline.client.objects
    remaining_daily = [key for key in pipeline.client.objects if key.startswith("daily/")]
    assert len(remaining_daily) == 3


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


def test_missing_bucket_or_recipient_fails_loudly(configured, pipeline, settings):
    settings.R2_BACKUP_BUCKET_NAME = ""

    with pytest.raises(CommandError, match="R2_BACKUP_BUCKET_NAME"):
        run_command()

    settings.R2_BACKUP_BUCKET_NAME = "berlek-backups-test"
    settings.BACKUP_AGE_RECIPIENT = ""

    with pytest.raises(CommandError, match="BACKUP_AGE_RECIPIENT"):
        run_command()

    assert pipeline.client.uploads == []


def test_unknown_environment_fails_loudly(configured, pipeline, settings):
    settings.BACKUP_ENVIRONMENT = "somewhere"

    with pytest.raises(CommandError, match="BACKUP_ENVIRONMENT"):
        run_command()

    assert pipeline.client.uploads == []
