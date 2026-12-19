"""Label format selection, link text and the content a renderer draws.

Pure Python: no Django, DRF or infrastructure imports belong here.
"""

from dataclasses import dataclass

from apps.catalog.rules import (
    KEYCHAIN_TAG_LABEL_FORMAT,
    is_piece_variant,
)
from apps.catalog.services import VariantRecord
from apps.printing.domain.job import PrintMedia

SHORT_LINK_HOST = "https://q.berlekgroup.com/c/"
NORMAL_LINK_HOST = "https://q.berlekgroup.com/"
OPTION_SEPARATOR = " · "


@dataclass(frozen=True, slots=True)
class LabelContent:
    """Everything one product label shows; it never carries a price."""

    store_name: str
    product_name: str
    sku: str
    option_text: str
    link: str
    code: str = ""


def normal_label_link(store_slug: str, sku: str) -> str:
    return f"{NORMAL_LINK_HOST}{store_slug}/{sku}"


def short_label_link(code: str) -> str:
    return f"{SHORT_LINK_HOST}{code}"


def choose_label_media(variant: VariantRecord) -> PrintMedia:
    """A keychain piece uses the 63x22 tag; every other variant uses the 2x1 label."""
    if variant.category_label_format == KEYCHAIN_TAG_LABEL_FORMAT and is_piece_variant(
        variant.option_values, variant.option_schema
    ):
        return PrintMedia.KEYCHAIN_TAG_63X22
    return PrintMedia.LABEL_2X1


def option_text(variant: VariantRecord) -> str:
    """The variant's option value labels in the category's schema order."""
    labels = []
    for option in variant.option_schema:
        code = option.get("code")
        value = variant.option_values.get(code)
        if value is None:
            continue
        label = value
        for definition in option.get("values", ()):
            if definition.get("code") == value:
                label = definition.get("label", value)
                break
        labels.append(str(label))
    return OPTION_SEPARATOR.join(labels)


def build_label_content(
    variant: VariantRecord,
    *,
    store_slug: str,
    store_name: str,
    code: str = "",
) -> LabelContent:
    media = choose_label_media(variant)
    if media is PrintMedia.KEYCHAIN_TAG_63X22:
        link = short_label_link(code)
    else:
        link = normal_label_link(store_slug, variant.sku)
    return LabelContent(
        store_name=store_name or store_slug,
        product_name=variant.product_name or variant.sku,
        sku=variant.sku,
        option_text=option_text(variant),
        link=link,
        code=code,
    )
