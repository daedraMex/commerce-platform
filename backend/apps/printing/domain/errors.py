"""Errors raised by printing use cases and the domain."""

from apps.shared.domain.exceptions import DomainError, NotFoundError


class PrintJobNotFound(NotFoundError):
    code = "print_job_not_found"


class PrintJobNotPending(DomainError):
    code = "print_job_not_pending"


class PrintJobNotClaimed(DomainError):
    code = "print_job_not_claimed"


class PrintJobResultConflict(DomainError):
    code = "print_job_result_conflict"


class AgentTokenInvalid(DomainError):
    code = "agent_token_invalid"


class InvalidPrinterRole(DomainError):
    code = "invalid_printer_role"


class InvalidPrintJob(DomainError):
    code = "validation_error"
