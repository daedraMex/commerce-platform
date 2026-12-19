"""Django implementations of the printing application ports (ADR-0040)."""

from datetime import datetime

from django.db import transaction
from django.utils import timezone

from apps.printing.application.ports import AgentTokenRecord
from apps.printing.domain.job import (
    PrinterRole,
    PrinterRoleStatus,
    PrintJob,
    PrintJobStatus,
    PrintLanguage,
    PrintMedia,
)
from apps.printing.infrastructure.models import PrintAgentToken
from apps.printing.infrastructure.models import PrinterRoleStatus as PrinterRoleStatusRow
from apps.printing.infrastructure.models import PrintJob as PrintJobRow

FINISHED_STATUSES = (PrintJobStatus.PRINTED.value, PrintJobStatus.FAILED.value)


def _job_record(row: PrintJobRow) -> PrintJob:
    return PrintJob(
        id=row.pk,
        store_id=row.store_id,
        variant_id=row.variant_id,
        role=PrinterRole(row.role),
        language=PrintLanguage(row.language),
        media=PrintMedia(row.media),
        dpi=row.dpi,
        copies=row.copies,
        payload=bytes(row.payload or b""),
        status=PrintJobStatus(row.status),
        lease_until=row.lease_until,
        attempts=row.attempts,
        error_code=row.error_code,
        requested_by_id=row.requested_by_id,
        claimed_by_id=row.claimed_by_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _token_record(row: PrintAgentToken) -> AgentTokenRecord:
    return AgentTokenRecord(
        id=row.pk,
        store_id=row.store_id,
        name=row.name,
        revoked_at=row.revoked_at,
    )


def _role_status(row: PrinterRoleStatusRow) -> PrinterRoleStatus:
    return PrinterRoleStatus(
        store_id=row.store_id,
        role=PrinterRole(row.role),
        last_seen_at=row.last_seen_at,
    )


class DjangoPrintJobRepository:
    """Store print jobs and role status, filtering every query by store."""

    def add(self, job: PrintJob) -> PrintJob:
        row = PrintJobRow.objects.create(
            store_id=job.store_id,
            variant_id=job.variant_id,
            role=job.role.value,
            language=job.language.value,
            media=job.media.value,
            dpi=job.dpi,
            copies=job.copies,
            payload=job.payload,
            status=job.status.value,
            lease_until=job.lease_until,
            attempts=job.attempts,
            error_code=job.error_code,
            requested_by_id=job.requested_by_id,
            claimed_by_id=job.claimed_by_id,
        )
        return _job_record(row)

    def get(self, store_id: int, job_id: int) -> PrintJob | None:
        row = PrintJobRow.objects.filter(pk=job_id, store_id=store_id).first()
        return _job_record(row) if row is not None else None

    def claim_next(
        self,
        store_id: int,
        role: PrinterRole,
        token_id: int,
        now: datetime,
        lease_until: datetime,
    ) -> PrintJob | None:
        with transaction.atomic():
            PrintJobRow.objects.filter(
                store_id=store_id,
                role=role.value,
                status=PrintJobStatus.CLAIMED.value,
                lease_until__lte=now,
            ).update(
                status=PrintJobStatus.PENDING.value,
                lease_until=None,
                claimed_by=None,
                updated_at=now,
            )
            row = (
                PrintJobRow.objects.select_for_update(skip_locked=True)
                .filter(
                    store_id=store_id,
                    role=role.value,
                    status=PrintJobStatus.PENDING.value,
                )
                .order_by("created_at", "pk")
                .first()
            )
            if row is None:
                return None
            row.status = PrintJobStatus.CLAIMED.value
            row.lease_until = lease_until
            row.attempts += 1
            row.claimed_by_id = token_id
            row.updated_at = now
            row.save(
                update_fields=["status", "lease_until", "attempts", "claimed_by", "updated_at"]
            )
            return _job_record(row)

    def report_result(
        self,
        store_id: int,
        job_id: int,
        token_id: int,
        status: str,
        error_code: str,
        now: datetime,
    ) -> PrintJob | None:
        with transaction.atomic():
            row = (
                PrintJobRow.objects.select_for_update().filter(pk=job_id, store_id=store_id).first()
            )
            if row is None or row.claimed_by_id != token_id:
                return None
            if row.status in (
                PrintJobStatus.PRINTED.value,
                PrintJobStatus.FAILED.value,
            ):
                return _job_record(row)
            if row.status != PrintJobStatus.CLAIMED.value:
                return None
            row.status = status
            row.error_code = error_code
            row.lease_until = None
            row.updated_at = now
            row.save(update_fields=["status", "error_code", "lease_until", "updated_at"])
            return _job_record(row)

    def record_heartbeat(
        self, store_id: int, roles: list[PrinterRole], now: datetime
    ) -> list[PrinterRoleStatus]:
        statuses = []
        for role in roles:
            row, _created = PrinterRoleStatusRow.objects.update_or_create(
                store_id=store_id,
                role=role.value,
                defaults={"last_seen_at": now},
            )
            statuses.append(_role_status(row))
        return statuses

    def role_statuses(self, store_id: int) -> list[PrinterRoleStatus]:
        rows = PrinterRoleStatusRow.objects.filter(store_id=store_id).order_by("role")
        return [_role_status(row) for row in rows]

    def prune_payloads(self, older_than: datetime, store_id: int | None = None) -> int:
        rows = PrintJobRow.objects.filter(
            created_at__lt=older_than, status__in=FINISHED_STATUSES
        ).exclude(payload=b"")
        if store_id is not None:
            rows = rows.filter(store_id=store_id)
        return rows.update(payload=b"", payload_pruned_at=timezone.now())


class DjangoAgentTokenRepository:
    """Store only agent token hashes and answer bearer authentication from them."""

    def add(self, store_id: int, name: str, token_hash: str) -> AgentTokenRecord:
        row = PrintAgentToken.objects.create(
            store_id=store_id,
            name=name,
            token_hash=token_hash,
        )
        return _token_record(row)

    def active_by_hash(self, token_hash: str) -> AgentTokenRecord | None:
        row = PrintAgentToken.objects.filter(
            token_hash=token_hash,
            revoked_at__isnull=True,
        ).first()
        return _token_record(row) if row is not None else None

    def revoke_by_id(self, token_id: int, now: datetime) -> bool:
        updated = PrintAgentToken.objects.filter(pk=token_id, revoked_at__isnull=True).update(
            revoked_at=now
        )
        return updated == 1

    def revoke_by_hash(self, token_hash: str, now: datetime) -> bool:
        updated = PrintAgentToken.objects.filter(
            token_hash=token_hash,
            revoked_at__isnull=True,
        ).update(revoked_at=now)
        return updated == 1

    def revoke_all_for_store(self, store_id: int, now: datetime) -> int:
        return PrintAgentToken.objects.filter(
            store_id=store_id,
            revoked_at__isnull=True,
        ).update(revoked_at=now)
