"""Platform tasks that belong to no single store (ADR-0037)."""

from celery import shared_task
from django.conf import settings
from django.core.management import call_command

from apps.shared.heartbeat import ping_heartbeat

DAILY = "daily"


@shared_task(name="apps.shared.tasks.backup_database")
def backup_database(mode=DAILY):
    """Run the backup, then ping the "Daily backup" heartbeat only after it succeeds."""
    call_command("backup_database", mode=mode)
    if mode == DAILY:
        ping_heartbeat(settings.BETTER_STACK_BACKUP_HEARTBEAT_URL)
