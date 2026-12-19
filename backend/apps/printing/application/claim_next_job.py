"""Atomically claim the next pending job for an agent's store and printer role."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from apps.printing.application.ports import PrintJobRepository
from apps.printing.domain.job import LEASE_SECONDS, PrinterRole, PrintJob


@dataclass(frozen=True, slots=True)
class ClaimNextJobCommand:
    store_id: int
    token_id: int
    role: PrinterRole
    now: datetime


class ClaimNextJob:
    """Release expired leases and claim the oldest pending job, or return None."""

    def __init__(self, *, repository: PrintJobRepository):
        self._repository = repository

    def __call__(self, command: ClaimNextJobCommand) -> PrintJob | None:
        lease_until = command.now + timedelta(seconds=LEASE_SECONDS)
        return self._repository.claim_next(
            command.store_id,
            command.role,
            command.token_id,
            command.now,
            lease_until,
        )
