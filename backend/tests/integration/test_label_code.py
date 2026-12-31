from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.catalog.models import Category, Product, ProductVariant
from apps.catalog.rules import is_valid_label_code
from apps.catalog.services import (
    CatalogServiceError,
    LabelCodeNotAllowed,
    StoreMismatch,
)
from apps.shared.domain.store import StoreReference
from apps.stores.models import Store
from config.dependencies import get_catalog_service
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

KEYCHAIN_OPTIONS = [
    {
        "code": "presentation",
        "label": "Presentation",
        "values": [
            {"code": "PZA", "label": "Piece", "pieces": 1},
            {"code": "MDC", "label": "Half dozen", "pieces": 6},
        ],
    },
    {
        "code": "character",
        "label": "Character",
        "values": [
            {"code": "TANJIRO", "label": "Tanjiro"},
            {"code": "MIX", "label": "Assorted"},
        ],
    },
]


def make_store(slug="home", name="Home"):
    return Store.objects.create(slug=slug, name=name)


def make_category(store, *, label_format=Category.LabelFormat.KEYCHAIN_TAG, options=None):
    return Category.objects.create(
        store=store,
        section=ensure_section(store),
        name="Llavero",
        slug="llavero",
        sku_code="LLA",
        shape=Category.Shape.CONTOUR,
        label_format=label_format,
        option_schema=KEYCHAIN_OPTIONS if options is None else options,
    )


def make_variant(store, category, *, sku, option_values=None):
    product = Product.objects.create(store=store, category=category, name=sku)
    return ProductVariant.objects.create(
        product=product,
        sku=sku,
        option_values=(
            {"presentation": "PZA", "character": "TANJIRO"}
            if option_values is None
            else option_values
        ),
        price=Decimal("99.00"),
        cost=Decimal("30.00"),
    )


def store_ref(store):
    return StoreReference(id=store.id, slug=store.slug)


@pytest.fixture
def service():
    return get_catalog_service()


def test_a_keychain_piece_starts_without_a_label_code(service):
    store = make_store()
    variant = make_variant(store, make_category(store), sku="LLA-00001-PZA-TANJIRO")

    assert variant.label_code == ""
    assert service.get_variant(store_ref(store), variant.id).label_code == ""


def test_ensure_label_code_generates_one_for_a_keychain_piece(service):
    store = make_store()
    variant = make_variant(store, make_category(store), sku="LLA-00001-PZA-TANJIRO")

    code = service.ensure_label_code(store_ref(store), variant_id=variant.id)

    assert is_valid_label_code(code)
    variant.refresh_from_db()
    assert variant.label_code == code


def test_ensure_label_code_is_idempotent(service):
    store = make_store()
    variant = make_variant(store, make_category(store), sku="LLA-00001-PZA-TANJIRO")

    first = service.ensure_label_code(store_ref(store), variant_id=variant.id)
    second = service.ensure_label_code(store_ref(store), variant_id=variant.id)

    assert second == first
    variant.refresh_from_db()
    assert variant.label_code == first


def test_ensure_label_code_returns_an_existing_code(service):
    store = make_store()
    variant = make_variant(store, make_category(store), sku="LLA-00001-PZA-TANJIRO")
    variant.label_code = "ACDE"
    variant.save()

    assert service.ensure_label_code(store_ref(store), variant_id=variant.id) == "ACDE"


def test_a_pack_variant_never_gets_a_label_code(service):
    store = make_store()
    variant = make_variant(
        store,
        make_category(store),
        sku="LLA-00001-MDC-MIX",
        option_values={"presentation": "MDC", "character": "MIX"},
    )

    with pytest.raises(LabelCodeNotAllowed):
        service.ensure_label_code(store_ref(store), variant_id=variant.id)

    variant.refresh_from_db()
    assert variant.label_code == ""


def test_a_standard_2x1_piece_never_gets_a_label_code(service):
    store = make_store()
    category = make_category(
        store,
        label_format=Category.LabelFormat.STANDARD_2X1,
        options=[],
    )
    variant = make_variant(store, category, sku="FRZ-00001", option_values={})

    with pytest.raises(LabelCodeNotAllowed):
        service.ensure_label_code(store_ref(store), variant_id=variant.id)

    variant.refresh_from_db()
    assert variant.label_code == ""


def test_a_label_code_is_unique_across_stores_ignoring_case(service):
    home = make_store()
    anime = make_store("anime", "Anime")
    home_variant = make_variant(home, make_category(home), sku="LLA-00001-PZA-TANJIRO")
    anime_variant = make_variant(anime, make_category(anime), sku="LLA-00002-PZA-TANJIRO")

    home_code = service.ensure_label_code(store_ref(home), variant_id=home_variant.id)
    anime_code = service.ensure_label_code(store_ref(anime), variant_id=anime_variant.id)

    assert home_code != anime_code
    with pytest.raises(IntegrityError), transaction.atomic():
        ProductVariant.objects.filter(pk=anime_variant.pk).update(label_code=home_code.lower())


def test_a_deactivated_variant_keeps_its_code_and_it_is_never_reused(service):
    store = make_store()
    category = make_category(store)
    first = make_variant(store, category, sku="LLA-00001-PZA-TANJIRO")
    first.label_code = "ACDE"
    first.is_active = False
    first.save()
    other = make_variant(store, category, sku="LLA-00002-PZA-TANJIRO")

    with pytest.raises(IntegrityError), transaction.atomic():
        ProductVariant.objects.filter(pk=other.pk).update(label_code="acde")

    assert service.ensure_label_code(store_ref(store), variant_id=other.id) != "ACDE"


def test_a_label_code_is_stored_uppercase():
    store = make_store()
    variant = make_variant(store, make_category(store), sku="LLA-00001-PZA-TANJIRO")

    variant.label_code = "acde"
    variant.save()

    variant.refresh_from_db()
    assert variant.label_code == "ACDE"


def test_a_label_code_must_use_the_alphabet():
    store = make_store()
    variant = make_variant(store, make_category(store), sku="LLA-00001-PZA-TANJIRO")

    variant.label_code = "ABCO"

    with pytest.raises(ValidationError) as error:
        variant.save()

    assert "label_code" in error.value.message_dict


def test_a_label_code_never_changes():
    store = make_store()
    variant = make_variant(store, make_category(store), sku="LLA-00001-PZA-TANJIRO")
    variant.label_code = "ACDE"
    variant.save()

    variant.label_code = "WXY2"
    with pytest.raises(ValidationError) as error:
        variant.save()

    assert "label_code" in error.value.message_dict
    variant.refresh_from_db()
    assert variant.label_code == "ACDE"


def test_ensure_label_code_refuses_another_stores_variant(service):
    home = make_store()
    anime = make_store("anime", "Anime")
    variant = make_variant(home, make_category(home), sku="LLA-00001-PZA-TANJIRO")

    with pytest.raises(StoreMismatch):
        service.ensure_label_code(store_ref(anime), variant_id=variant.id)


def test_ensure_label_code_fails_after_exhausting_collisions(service, monkeypatch):
    store = make_store()
    category = make_category(store)
    variant = make_variant(store, category, sku="LLA-00001-PZA-TANJIRO")

    monkeypatch.setattr(
        "apps.catalog.services.generate_label_code",
        lambda: "ACDE",
    )
    existing = make_variant(store, category, sku="LLA-00002-PZA-TANJIRO")
    existing.label_code = "ACDE"
    existing.save()

    with pytest.raises(CatalogServiceError):
        service.ensure_label_code(store_ref(store), variant_id=variant.id)

    variant.refresh_from_db()
    assert variant.label_code == ""
