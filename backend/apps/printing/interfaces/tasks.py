"""Maintenance tasks for the printing module (ADR-0040)."""

from celery import shared_task
from django.utils import timezone

from apps.printing.application.prune_print_jobs import PrunePrintJobPayloads
from config.dependencies import get_print_job_repository


@shared_task(name="apps.printing.tasks.prune_print_job_payloads")
def prune_print_job_payloads(store_id=None):
    """Blank rendered payloads older than the retention window for one or every store."""
    return PrunePrintJobPayloads(repository=get_print_job_repository())(
        timezone.now(), store_id=store_id
    )
