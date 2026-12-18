"""Print job vocabulary and state rules (ADR-0040).

Pure Python: no Django, DRF or infrastructure imports belong here.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from apps.printing.domain.errors import PrintJobNotClaimed, PrintJobNotPending

# A claimed job is held for this long before another agent may claim it again.
LEASE_SECONDS = 60
# A printer role with no heartbeat for this long is shown offline.
OFFLINE_AFTER_SECONDS = 30
# A job keeps its rendered payload for this long; the status row is never deleted.
PAYLOAD_RETENTION_DAYS = 30
# Product labels are rendered at this resolution.
PRODUCT_LABEL_DPI = 203


class PrintJobStatus(StrEnum):
    PENDING = "pending"
    CLAIMED = "claimed"
    PRINTED = "printed"
    FAILED = "failed"


TERMINAL_STATUSES = frozenset({PrintJobStatus.PRINTED, PrintJobStatus.FAILED})


class PrinterRole(StrEnum):
    PRODUCT_LABEL = "product_label"
    RECEIPT = "receipt"
    SHIPPING_LABEL = "shipping_label"


class PrintLanguage(StrEnum):
    TSPL = "tspl"
    ESCPOS = "escpos"


class PrintMedia(StrEnum):
    KEYCHAIN_TAG_63X22 = "keychain_tag_63x22"
    LABEL_2X1 = "label_2x1"


@dataclass(frozen=True, slots=True)
class PrintJob:
    """One rendered print request, stored with its bytes so a later edit cannot change it."""

    id: int | None
    store_id: int
    variant_id: int | None
    role: PrinterRole
    language: PrintLanguage
    media: PrintMedia
    dpi: int
    copies: int
    payload: bytes
    status: PrintJobStatus = PrintJobStatus.PENDING
    lease_until: datetime | None = None
    attempts: int = 0
    error_code: str = ""
    requested_by_id: int | None = None
    claimed_by_id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def lease_expired(self, now: datetime) -> bool:
        return (
            self.status is PrintJobStatus.CLAIMED
            and self.lease_until is not None
            and self.lease_until <= now
        )

    def claimed(self, *, token_id: int, now: datetime) -> "PrintJob":
        if self.status is not PrintJobStatus.PENDING:
            raise PrintJobNotPending("Only a pending job can be claimed.")
        return _replace(
            self,
            status=PrintJobStatus.CLAIMED,
            attempts=self.attempts + 1,
            claimed_by_id=token_id,
            lease_until=now + timedelta(seconds=LEASE_SECONDS),
            updated_at=now,
        )

    def released_to_pending(self, now: datetime) -> "PrintJob":
        if self.status is not PrintJobStatus.CLAIMED:
            return self
        return _replace(
            self,
            status=PrintJobStatus.PENDING,
            lease_until=None,
            claimed_by_id=None,
            updated_at=now,
        )

    def finished(self, *, status: PrintJobStatus, error_code: str, now: datetime) -> "PrintJob":
        if self.status in TERMINAL_STATUSES:
            return self
        if self.status is not PrintJobStatus.CLAIMED:
            raise PrintJobNotClaimed("Only a claimed job can report a result.")
        return _replace(
            self,
            status=status,
            lease_until=None,
            error_code=error_code,
            updated_at=now,
        )


def _replace(job: PrintJob, **changes) -> PrintJob:
    values = {field: getattr(job, field) for field in job.__dataclass_fields__}
    values.update(changes)
    return PrintJob(**values)


@dataclass(frozen=True, slots=True)
class PrinterRoleStatus:
    """The last time an agent reported a printer role present."""

    store_id: int
    role: PrinterRole
    last_seen_at: datetime

    def is_online(self, now: datetime) -> bool:
        return now - self.last_seen_at <= timedelta(seconds=OFFLINE_AFTER_SECONDS)
