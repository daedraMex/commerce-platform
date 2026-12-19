"""Ports the printing application layer needs, implemented in infrastructure.

Pure Python: no Django, DRF or infrastructure imports belong here.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from apps.catalog.services import VariantRecord
from apps.printing.domain.job import PrinterRole, PrinterRoleStatus, PrintJob
from apps.printing.domain.label import LabelContent
from apps.shared.domain.store import StoreReference


@dataclass(frozen=True, slots=True)
class AgentTokenRecord:
    id: int
    store_id: int
    name: str
    revoked_at: datetime | None = None


class PrintCatalog(Protocol):
    """The catalog operations a label job needs, always scoped to one store."""

    def get_variant(self, store: StoreReference, variant_id: int) -> VariantRecord | None: ...

    def ensure_label_code(self, store: StoreReference, *, variant_id: int) -> str: ...


class LabelRenderer(Protocol):
    """Render a whole label into the printer's language."""

    def render(self, content: LabelContent, media, copies: int = 1) -> bytes: ...


class PrintJobRepository(Protocol):
    """Persist print jobs and printer role status, always filtering by store."""

    def add(self, job: PrintJob) -> PrintJob: ...

    def get(self, store_id: int, job_id: int) -> PrintJob | None: ...

    def claim_next(
        self,
        store_id: int,
        role: PrinterRole,
        token_id: int,
        now: datetime,
        lease_until: datetime,
    ) -> PrintJob | None: ...

    def report_result(
        self,
        store_id: int,
        job_id: int,
        token_id: int,
        status: str,
        error_code: str,
        now: datetime,
    ) -> PrintJob | None: ...

    def record_heartbeat(
        self, store_id: int, roles: list[PrinterRole], now: datetime
    ) -> list[PrinterRoleStatus]: ...

    def role_statuses(self, store_id: int) -> list[PrinterRoleStatus]: ...

    def prune_payloads(self, older_than: datetime, store_id: int | None = None) -> int: ...


class AgentTokenRepository(Protocol):
    """Store hashed agent tokens; the plaintext token is never persisted."""

    def add(self, store_id: int, name: str, token_hash: str) -> AgentTokenRecord: ...

    def active_by_hash(self, token_hash: str) -> AgentTokenRecord | None: ...

    def revoke_by_id(self, token_id: int, now: datetime) -> bool: ...

    def revoke_by_hash(self, token_hash: str, now: datetime) -> bool: ...

    def revoke_all_for_store(self, store_id: int, now: datetime) -> int: ...
