"""Prune old rendered payloads while keeping every job's status row."""

from datetime import datetime, timedelta

from apps.printing.application.ports import PrintJobRepository
from apps.printing.domain.job import PAYLOAD_RETENTION_DAYS


class PrunePrintJobPayloads:
    """Blank the bytes of jobs older than the retention window."""

    def __init__(self, *, repository: PrintJobRepository):
        self._repository = repository

    def __call__(self, now: datetime, store_id: int | None = None) -> int:
        older_than = now - timedelta(days=PAYLOAD_RETENTION_DAYS)
        return self._repository.prune_payloads(older_than, store_id=store_id)
