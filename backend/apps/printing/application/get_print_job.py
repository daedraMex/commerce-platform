"""Read one print job of a store for the staff status view."""

from dataclasses import dataclass

from apps.printing.application.ports import PrintJobRepository
from apps.printing.domain.errors import PrintJobNotFound
from apps.printing.domain.job import PrintJob
from apps.shared.domain.permissions import MANAGE_CATALOG
from apps.shared.domain.ports import Authorizer
from apps.shared.domain.store import StoreReference


@dataclass(frozen=True, slots=True)
class GetPrintJobCommand:
    store: StoreReference
    user_id: int
    job_id: int


class GetPrintJob:
    """Authorize and return one job of the request's store; another store's id is 404."""

    def __init__(self, *, repository: PrintJobRepository, authorizer: Authorizer):
        self._repository = repository
        self._authorizer = authorizer

    def __call__(self, command: GetPrintJobCommand) -> PrintJob:
        self._authorizer.require(command.user_id, command.store, MANAGE_CATALOG)
        job = self._repository.get(command.store.id, command.job_id)
        if job is None:
            raise PrintJobNotFound("No print job matches this id in this store.")
        return job
