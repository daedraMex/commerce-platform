"""Create and render one product label job (ADR-0040)."""

from dataclasses import dataclass

from apps.printing.application.ports import LabelRenderer, PrintCatalog, PrintJobRepository
from apps.printing.domain.errors import InvalidPrintJob
from apps.printing.domain.job import (
    PRODUCT_LABEL_DPI,
    PrinterRole,
    PrintJob,
    PrintLanguage,
    PrintMedia,
)
from apps.printing.domain.label import build_label_content, choose_label_media
from apps.shared.domain.exceptions import NotFoundError
from apps.shared.domain.permissions import MANAGE_CATALOG
from apps.shared.domain.ports import Authorizer
from apps.shared.domain.store import StoreReference


@dataclass(frozen=True, slots=True)
class CreateLabelJobCommand:
    store: StoreReference
    user_id: int
    variant_id: int
    copies: int


class CreateLabelJob:
    """Authorize, choose the format, render the label and store the finished bytes."""

    def __init__(
        self,
        *,
        repository: PrintJobRepository,
        catalog: PrintCatalog,
        renderer: LabelRenderer,
        authorizer: Authorizer,
    ):
        self._repository = repository
        self._catalog = catalog
        self._renderer = renderer
        self._authorizer = authorizer

    def __call__(self, command: CreateLabelJobCommand) -> PrintJob:
        self._authorizer.require(command.user_id, command.store, MANAGE_CATALOG)
        if command.copies < 1:
            raise InvalidPrintJob("The copies must be a positive integer.")

        variant = self._catalog.get_variant(command.store, command.variant_id)
        if variant is None:
            raise NotFoundError("No variant matches this id in this store.")

        media = choose_label_media(variant)
        code = ""
        if media is PrintMedia.KEYCHAIN_TAG_63X22:
            code = self._catalog.ensure_label_code(command.store, variant_id=variant.id)

        content = build_label_content(
            variant,
            store_slug=command.store.slug,
            store_name=command.store.name,
            code=code,
        )
        payload = self._renderer.render(content, media, copies=command.copies)
        job = PrintJob(
            id=None,
            store_id=command.store.id,
            variant_id=variant.id,
            role=PrinterRole.PRODUCT_LABEL,
            language=PrintLanguage.TSPL,
            media=media,
            dpi=PRODUCT_LABEL_DPI,
            copies=command.copies,
            payload=payload,
            requested_by_id=command.user_id,
        )
        return self._repository.add(job)
