from decimal import Decimal
from urllib.parse import quote

import pytest
from django.core.exceptions import ValidationError

from apps.catalog.models import Category, Product, ProductVariant
from apps.shared.domain.store import is_reserved_root_segment
from apps.stores.models import Store
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

SHARED_NUMBER = "5215512345678"


@pytest.fixture(autouse=True)
def shared_whatsapp_number(settings):
    settings.LABEL_WHATSAPP_NUMBER = SHARED_NUMBER


def make_store(slug="home", name="Home", **kwargs):
    return Store.objects.create(slug=slug, name=name, **kwargs)


def make_variant(
    store,
    *,
    code="ACDE",
    sku="LLA-00001-PZA-TANJIRO",
    variant_active=True,
    product_active=True,
    category_active=True,
    store_active=True,
    name="Llavero",
):
    if not store_active:
        store.is_active = False
        store.save()
    category = Category.objects.create(
        store=store,
        section=ensure_section(store),
        name="Llavero",
        slug="llavero",
        sku_code="LLA",
        shape=Category.Shape.CONTOUR,
        label_format=Category.LabelFormat.KEYCHAIN_TAG,
        option_schema=[],
    )
    if not category_active:
        category.is_active = False
        category.save()
    product = Product.objects.create(
        store=store,
        category=category,
        name=name,
        is_active=product_active,
    )
    return ProductVariant.objects.create(
        product=product,
        sku=sku,
        label_code=code,
        option_values={},
        price=Decimal("99.00"),
        cost=Decimal("30.00"),
        is_active=variant_active,
    )


def whatsapp_url(number, text):
    return f"https://wa.me/{number}?text={quote(text, safe='')}"


def test_a_short_label_resolves_the_same_target_as_the_normal_link(client):
    store = make_store()
    variant = make_variant(store)

    response = client.get(f"/c/{variant.label_code}")

    assert response.status_code == 302
    assert response.url == whatsapp_url(
        SHARED_NUMBER,
        "Hola Home, me interesa LLA-00001-PZA-TANJIRO",
    )


def test_a_short_label_matches_ignoring_case(client):
    store = make_store()
    make_variant(store, code="ACDE")

    response = client.get("/c/acde")

    assert response.status_code == 302
    assert response.url == whatsapp_url(
        SHARED_NUMBER,
        "Hola Home, me interesa LLA-00001-PZA-TANJIRO",
    )


@pytest.mark.parametrize("path", ["/C/ACDE", "/C/ACDE/", "/C/acde"])
def test_the_uppercased_printed_short_link_path_resolves(client, path):
    store = make_store()
    make_variant(store, code="ACDE")

    lower = client.get("/c/ACDE")
    response = client.get(path)

    assert response.status_code == 302
    assert response.url == lower.url


def test_a_short_label_accepts_a_trailing_slash(client):
    store = make_store()
    variant = make_variant(store)

    response = client.get(f"/c/{variant.label_code}/")

    assert response.status_code == 302


def test_a_short_label_accepts_head_and_rejects_other_methods(client):
    store = make_store()
    variant = make_variant(store)

    assert client.head(f"/c/{variant.label_code}").status_code == 302
    assert client.post(f"/c/{variant.label_code}").status_code == 405


@pytest.mark.parametrize(
    "flags",
    [
        {"variant_active": False},
        {"product_active": False},
        {"category_active": False},
        {"store_active": False},
    ],
)
def test_an_inactive_label_target_gets_the_friendly_404(client, flags):
    store = make_store(name="Tienda Oculta")
    make_variant(store, **flags)

    response = client.get("/c/ACDE")

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"
    body = response.content.decode()
    assert "Producto no disponible" in body
    assert "Tienda Oculta" not in body
    assert "wa.me" not in body


def test_an_unknown_code_gets_the_friendly_404_without_store_data(client):
    make_store(slug="home", name="Home")

    response = client.get("/c/ZZZZ")

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"
    body = response.content.decode()
    assert "Producto no disponible" in body
    assert "Home" not in body
    assert "wa.me" not in body


def test_a_code_with_no_configured_number_gets_the_friendly_404(client, settings):
    settings.LABEL_WHATSAPP_NUMBER = ""
    store = make_store(name="Home")
    make_variant(store)

    response = client.get("/c/ACDE")

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"
    assert "Producto no disponible" in response.content.decode()


def test_each_store_answers_its_own_code_with_its_own_number(client):
    home = make_store(whatsapp_number="5215511111111")
    anime = make_store("anime", "Anime", whatsapp_number="5215522222222")
    make_variant(home, code="ACDE", sku="LLA-00001-PZA-TANJIRO")
    make_variant(anime, code="WXY2", sku="LLA-00002-PZA-TANJIRO")

    home_response = client.get("/c/ACDE")
    anime_response = client.get("/c/WXY2")

    assert home_response.url == whatsapp_url(
        "5215511111111",
        "Hola Home, me interesa LLA-00001-PZA-TANJIRO",
    )
    assert anime_response.url == whatsapp_url(
        "5215522222222",
        "Hola Anime, me interesa LLA-00002-PZA-TANJIRO",
    )


def test_c_is_reserved_at_the_root_and_cannot_be_a_store_slug():
    assert is_reserved_root_segment("c")
    assert is_reserved_root_segment("C")

    store = Store(slug="c", name="C")

    with pytest.raises(ValidationError) as error:
        store.full_clean()

    assert "reserved_store_slug" in error.value.error_dict["slug"][0].code


def test_the_public_catalog_api_never_exposes_the_label_code(client):
    store = make_store()
    make_variant(store, code="ACDE")

    products = client.get("/api/v1/catalog/products/", HTTP_X_STORE="home")
    variants = client.get("/api/v1/catalog/variants/LLA-00001-PZA-TANJIRO/", HTTP_X_STORE="home")

    assert products.status_code == 200
    assert variants.status_code == 200
    assert "label_code" not in products.content.decode()
    assert "ACDE" not in products.content.decode()
    assert "label_code" not in variants.content.decode()
    assert "ACDE" not in variants.content.decode()


LABEL_HOST = "q.berlekgroup.com"
OTHER_HOST = "api.berlekgroup.com"


@pytest.fixture
def label_host(settings):
    settings.LABEL_HOST = LABEL_HOST
    settings.ALLOWED_HOSTS = ["*"]
    return LABEL_HOST


def test_the_label_host_serves_the_short_link(client, label_host):
    store = make_store()
    make_variant(store, code="ACDE")

    response = client.get("/c/ACDE", HTTP_HOST=label_host)

    assert response.status_code == 302


def test_the_uppercased_short_link_resolves_on_the_label_host(client, label_host):
    store = make_store()
    make_variant(store, code="ACDE")

    response = client.get("/C/ACDE", HTTP_HOST=LABEL_HOST.upper())

    assert response.status_code == 302


def test_another_host_never_answers_the_short_link(client, label_host):
    store = make_store()
    make_variant(store, code="ACDE")

    response = client.get("/c/ACDE", HTTP_HOST=OTHER_HOST)

    assert response.status_code == 404
    assert "wa.me" not in response.content.decode()
