"""Record which printer roles an agent reports present right now."""

from dataclasses import dataclass
from datetime import datetime

from apps.printing.application.ports import PrintJobRepository
from apps.printing.domain.job import PrinterRole, PrinterRoleStatus


@dataclass(frozen=True, slots=True)
class RecordHeartbeatCommand:
    store_id: int
    roles: list[PrinterRole]
    now: datetime


class RecordHeartbeat:
    """Update the last-seen time of every role the agent says is present."""

    def __init__(self, *, repository: PrintJobRepository):
        self._repository = repository

    def __call__(self, command: RecordHeartbeatCommand) -> list[PrinterRoleStatus]:
        return self._repository.record_heartbeat(command.store_id, command.roles, command.now)
