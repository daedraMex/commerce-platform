"""Dump, encrypt and upload a restorable PostgreSQL backup.

The daily Celery beat task runs the default mode; the release pipeline runs the
predeploy mode before production migrations. See docs/deployment.md.
"""

import logging
import os
import re
import subprocess
import tempfile
from datetime import UTC
from pathlib import Path

import boto3
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.shared import notifications

logger = logging.getLogger(__name__)

DAILY = "daily"
MONTHLY = "monthly"
PREDEPLOY = "predeploy"

PRODUCTION = "production"
STAGING = "staging"

UNSAFE_VERSION_CHARACTERS = re.compile(r"[^A-Za-z0-9._-]+")


def current_time():
    return timezone.now()


def normalize_environment(value):
    environment = str(value or "").strip().lower()
    if environment in {PRODUCTION, STAGING}:
        return environment
    raise CommandError("BACKUP_ENVIRONMENT must be set to production or staging.")


def prefixes_for(mode, environment, day):
    if environment == STAGING:
        if mode != DAILY:
            raise CommandError("Staging writes only daily backups; predeploy is production-only.")
        return [DAILY]
    if mode == PREDEPLOY:
        return [PREDEPLOY]
    prefixes = [DAILY]
    if day == 1:
        prefixes.append(MONTHLY)
    return prefixes


def safe_version(app_version):
    version = UNSAFE_VERSION_CHARACTERS.sub("-", str(app_version or "")).strip("-")
    return version or "dev"


def backup_key(prefix, *, timestamp, app_version, filename):
    return f"{prefix}/{timestamp}-{safe_version(app_version)}-{filename}.age"


def database_connection():
    database = settings.DATABASES["default"]
    arguments = []
    if database.get("HOST"):
        arguments += ["--host", str(database["HOST"])]
    if database.get("PORT"):
        arguments += ["--port", str(database["PORT"])]
    if database.get("USER"):
        arguments += ["--username", str(database["USER"])]
    environment = {}
    if database.get("PASSWORD"):
        environment["PGPASSWORD"] = str(database["PASSWORD"])
    return arguments, str(database.get("NAME") or ""), environment


def pg_dump_arguments(connection, database_name):
    arguments = list(connection)
    if database_name:
        arguments += ["--dbname", database_name]
    return arguments


def pg_dumpall_arguments(connection, database_name):
    arguments = list(connection)
    if database_name:
        # pg_dumpall's --dbname takes a connection string, so a bare database name
        # must go through --database (the alternative default database) instead.
        arguments += ["--database", database_name]
    return arguments


def run_command(command, *, environment=None):
    try:
        subprocess.run(
            command,
            check=True,
            env={**os.environ, **(environment or {})},
        )
    except FileNotFoundError as error:
        raise CommandError(f"Required command not found: {command[0]}") from error
    except subprocess.CalledProcessError as error:
        raise CommandError(
            f"Command failed with exit code {error.returncode}: {' '.join(command)}"
        ) from error


def dump_database(database_dump, globals_dump):
    connection, database_name, environment = database_connection()
    run_command(
        [
            "pg_dump",
            "-Fc",
            "--file",
            str(database_dump),
            *pg_dump_arguments(connection, database_name),
        ],
        environment=environment,
    )
    run_command(
        [
            "pg_dumpall",
            "--globals-only",
            "--file",
            str(globals_dump),
            *pg_dumpall_arguments(connection, database_name),
        ],
        environment=environment,
    )


def encrypt_file(source, destination, recipient):
    run_command(
        [
            "age",
            "--encrypt",
            "--recipient",
            recipient,
            "--output",
            str(destination),
            str(source),
        ]
    )


def create_s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.R2_ENDPOINT_URL or None,
        aws_access_key_id=settings.R2_BACKUP_ACCESS_KEY_ID or None,
        aws_secret_access_key=settings.R2_BACKUP_SECRET_ACCESS_KEY or None,
        region_name=settings.R2_REGION_NAME,
    )


def upload_file(client, bucket, key, path):
    client.upload_file(str(path), bucket, key)


def notify_failure(*, environment, mode, step, error):
    """Alert Telegram without ever putting a URL, key, recipient or dump in the message."""
    detail = (
        f"Environment: {environment}\nMode: {mode}\nStep: {step}\nError: {type(error).__name__}"
    )
    try:
        notifications.notify_operational_failure("backup", detail)
    except Exception as notification_error:
        # A broken notifier must never hide the backup failure the caller has to see.
        logger.warning(
            "Backup failure notification failed",
            extra={"error": type(notification_error).__name__},
        )


class Command(BaseCommand):
    help = "Dump the database, encrypt it with age and upload it to the backup bucket."

    def add_arguments(self, parser):
        parser.add_argument(
            "--mode",
            choices=(DAILY, PREDEPLOY),
            default=DAILY,
            help="daily for the scheduled backup, predeploy before production migrations.",
        )

    def handle(self, *args, mode=DAILY, **options):
        bucket = str(settings.R2_BACKUP_BUCKET_NAME or "").strip()
        recipient = str(settings.BACKUP_AGE_RECIPIENT or "").strip()
        environment = normalize_environment(settings.BACKUP_ENVIRONMENT)
        if not bucket:
            raise CommandError("R2_BACKUP_BUCKET_NAME must be set to upload backups.")
        if not recipient:
            raise CommandError("BACKUP_AGE_RECIPIENT must be set to encrypt backups.")
        if not settings.R2_BACKUP_ACCESS_KEY_ID or not settings.R2_BACKUP_SECRET_ACCESS_KEY:
            raise CommandError(
                "R2_BACKUP_ACCESS_KEY_ID and R2_BACKUP_SECRET_ACCESS_KEY must be set "
                "to upload backups."
            )

        now = current_time()
        timestamp = now.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        prefixes = prefixes_for(mode, environment, now.day)
        step = "connect"

        try:
            client = create_s3_client()

            with tempfile.TemporaryDirectory(prefix="database-backup-") as directory:
                workdir = Path(directory)
                plain_database = workdir / "database.dump"
                plain_globals = workdir / "globals.sql"
                encrypted_database = workdir / "database.dump.age"
                encrypted_globals = workdir / "globals.sql.age"

                step = "dump"
                dump_database(plain_database, plain_globals)
                step = "encrypt"
                encrypt_file(plain_database, encrypted_database, recipient)
                encrypt_file(plain_globals, encrypted_globals, recipient)
                plain_database.unlink()
                plain_globals.unlink()

                step = "upload"
                files = [
                    ("database.dump", encrypted_database),
                    ("globals.sql", encrypted_globals),
                ]
                for prefix in prefixes:
                    for filename, path in files:
                        key = backup_key(
                            prefix,
                            timestamp=timestamp,
                            app_version=settings.APP_VERSION,
                            filename=filename,
                        )
                        upload_file(client, bucket, key, path)
                        self.stdout.write(f"Uploaded {key}")
        except Exception as error:
            notify_failure(environment=environment, mode=mode, step=step, error=error)
            raise
