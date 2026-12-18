"""Record a claimed job's printed or failed result from its claiming agent."""

from dataclasses import dataclass
from datetime import datetime

from apps.printing.application.ports import PrintJobRepository
from apps.printing.domain.errors import (
    InvalidPrintJob,
    PrintJobNotFound,
    PrintJobResultConflict,
)
from apps.printing.domain.job import TERMINAL_STATUSES, PrintJob, PrintJobStatus


@dataclass(frozen=True, slots=True)
class ReportJobResultCommand:
    store_id: int
    token_id: int
    job_id: int
    status: str
    error_code: str
    now: datetime


class ReportJobResult:
    """Accept only printed or failed, and only from the token that claimed the job."""

    def __init__(self, *, repository: PrintJobRepository):
        self._repository = repository

    def __call__(self, command: ReportJobResultCommand) -> PrintJob:
        try:
            status = PrintJobStatus(command.status)
        except ValueError as error:
            raise InvalidPrintJob("The result status must be printed or failed.") from error
        if status not in (PrintJobStatus.PRINTED, PrintJobStatus.FAILED):
            raise InvalidPrintJob("The result status must be printed or failed.")
        error_code = (command.error_code or "").strip()
        if status is PrintJobStatus.FAILED and not error_code:
            raise InvalidPrintJob("A failed job needs an error code.")

        job = self._repository.report_result(
            command.store_id,
            command.job_id,
            command.token_id,
            status.value,
            error_code if status is PrintJobStatus.FAILED else "",
            command.now,
        )
        if job is None:
            raise PrintJobNotFound("No print job matches this id for this agent.")
        if job.status in TERMINAL_STATUSES and job.status is not status:
            raise PrintJobResultConflict("The job already finished with another result.")
        return job
