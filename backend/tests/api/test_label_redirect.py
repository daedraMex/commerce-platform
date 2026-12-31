import json
from decimal import Decimal
from urllib.parse import quote

import pytest
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.management import call_command
from django.test import override_settings

from apps.catalog.models import Category, Product, ProductVariant
from apps.stores.models import Store
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

SHARED_NUMBER = "5215512345678"


@pytest.fixture(autouse=True)
def shared_whatsapp_number(settings):
    settings.LABEL_WHATSAPP_NUMBER = SHARED_NUMBER


def make_store(slug="home", name="Home", **kwargs):
    return Store.objects.create(slug=slug, name=name, **kwargs)


def make_variant(store, *, sku="FRZ-00001-MAT", variant_active=True, product_active=True):
    category = Category.objects.create(
        store=store,
        section=ensure_section(store),
        name="Frazada",
        sku_code="FRZ",
        shape=Category.Shape.RECTANGLE,
        option_schema=[],
        attribute_schema=[],
    )
    product = Product.objects.create(
        store=store,
        category=category,
        name="Frazada Térmica",
        is_active=product_active,
    )
    return ProductVariant.objects.create(
        product=product,
        sku=sku,
        option_values={},
        price=Decimal("499.00"),
        cost=Decimal("200.00"),
        is_active=variant_active,
    )


def whatsapp_url(number, text):
    return f"https://wa.me/{number}?text={quote(text, safe='')}"


def test_a_known_label_redirects_to_whatsapp_with_the_encoded_text(client):
    store = make_store()
    variant = make_variant(store)

    response = client.get(f"/{store.slug}/{variant.sku}")

    assert response.status_code == 302
    assert response.url == whatsapp_url(
        SHARED_NUMBER,
        "Hola Home, me interesa FRZ-00001-MAT",
    )
    assert "%2C" in response.url


def test_the_sku_is_url_encoded_in_the_whatsapp_text(client):
    store = make_store()
    variant = make_variant(store, sku="FRZ 01")

    response = client.get(f"/{store.slug}/{quote(variant.sku, safe='')}")

    assert response.status_code == 302
    assert "FRZ%2001" in response.url
    assert "FRZ 01" not in response.url


def test_a_store_whatsapp_number_overrides_the_shared_number(client):
    store = make_store(whatsapp_number="+52 1 55 9876 5432")
    variant = make_variant(store)

    response = client.get(f"/{store.slug}/{variant.sku}")

    assert response.status_code == 302
    assert response.url == whatsapp_url(
        "5215598765432",
        "Hola Home, me interesa FRZ-00001-MAT",
    )


def test_an_unknown_store_gets_a_noindex_404_without_store_data(client):
    make_store(slug="home", name="Home")

    response = client.get("/desconocida/FRZ-00001-MAT")

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"
    body = response.content.decode()
    assert "noindex" in body
    assert "Producto no disponible" in body
    assert "Home" not in body
    assert "wa.me" not in body


def test_an_inactive_store_is_treated_as_unknown(client):
    store = make_store(slug="home", name="Tienda Oculta", is_active=False)
    variant = make_variant(store)

    response = client.get(f"/{store.slug}/{variant.sku}")

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"
    assert "Tienda Oculta" not in response.content.decode()


def test_an_unknown_sku_lists_the_known_store_and_its_contact_link(client):
    make_store(slug="home", name="Home")

    response = client.get("/home/NO-EXISTE")

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"
    body = response.content.decode()
    assert "Producto no disponible" in body
    assert "Home" in body
    assert whatsapp_url(SHARED_NUMBER, "Hola Home") in body
    assert "NO-EXISTE" not in body


def test_a_known_store_does_not_answer_another_stores_sku(client):
    make_store(slug="home", name="Home")
    anime = make_store(slug="anime", name="Anime")
    make_variant(anime, sku="ANM-00001")

    response = client.get("/home/ANM-00001")

    assert response.status_code == 404
    assert "Anime" not in response.content.decode()


@pytest.mark.parametrize(
    "variant_options",
    [
        {"variant_active": False},
        {"product_active": False},
    ],
)
def test_an_inactive_sku_gets_the_friendly_404(client, variant_options):
    store = make_store()
    make_variant(store, **variant_options)

    response = client.get(f"/{store.slug}/FRZ-00001-MAT")

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"
    assert "Producto no disponible" in response.content.decode()


def test_an_inactive_category_gets_the_friendly_404(client):
    store = make_store()
    variant = make_variant(store)
    variant.product.category.is_active = False
    variant.product.category.save()

    response = client.get(f"/{store.slug}/{variant.sku}")

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"


def test_a_label_without_any_configured_number_gets_the_friendly_404(client, settings):
    settings.LABEL_WHATSAPP_NUMBER = ""
    store = make_store()
    make_variant(store)

    response = client.get("/home/FRZ-00001-MAT")

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"


def test_a_label_with_an_uppercase_store_redirects_like_the_lowercase_one(client):
    store = make_store()
    variant = make_variant(store)

    response = client.get(f"/HOME/{variant.sku}")

    assert response.status_code == 302
    assert response.url == whatsapp_url(
        SHARED_NUMBER,
        "Hola Home, me interesa FRZ-00001-MAT",
    )


def test_a_label_with_a_trailing_slash_redirects(client):
    store = make_store()
    variant = make_variant(store)

    response = client.get(f"/{store.slug}/{variant.sku}/")

    assert response.status_code == 302
    assert response.url == whatsapp_url(
        SHARED_NUMBER,
        "Hola Home, me interesa FRZ-00001-MAT",
    )


@pytest.mark.parametrize("path", ["/", "/home", "/home/FRZ-00001-MAT/extra", "/Home_x/SKU"])
def test_a_root_path_that_is_not_a_label_link_gets_the_friendly_404(client, path):
    make_store(slug="home", name="Home")

    response = client.get(path)

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"
    body = response.content.decode()
    assert "Producto no disponible" in body
    assert "Home" not in body
    assert "wa.me" not in body


@pytest.mark.parametrize("path", ["/api/v1/no-such-route/", "/admin/no-such-page/"])
def test_reserved_prefixes_never_answer_with_the_label_page(admin_client, path):
    response = admin_client.get(path)

    assert response.status_code == 404
    assert "Producto no disponible" not in response.content.decode()


@pytest.mark.parametrize("path", ["/admin", "/api", "/media", "/static"])
def test_reserved_names_without_a_trailing_slash_are_not_label_pages(client, path):
    response = client.get(path)

    assert "Producto no disponible" not in response.content.decode()


def test_the_admin_without_a_trailing_slash_keeps_its_slash_redirect(client):
    response = client.get("/admin")

    assert response.status_code == 301
    assert response.url == "/admin/"


LABEL_HOST = "q.berlekgroup.com"
OTHER_HOST = "api.berlekgroup.com"


@pytest.fixture
def label_host(settings):
    settings.LABEL_HOST = LABEL_HOST
    settings.ALLOWED_HOSTS = ["*"]
    return LABEL_HOST


@pytest.fixture
def collected_static(tmp_path):
    static_root = tmp_path / "staticfiles"
    with override_settings(DEBUG=False, STATIC_ROOT=static_root):
        call_command("collectstatic", "--noinput", verbosity=0)
        yield static_root


@pytest.mark.parametrize(
    "path",
    [
        "/{store}/{sku}",
        "/{store}/{sku}/",
        "/{STORE}/{sku}",
    ],
)
def test_the_label_host_keeps_serving_label_links(client, label_host, path):
    store = make_store()
    variant = make_variant(store)

    response = client.get(
        path.format(store=store.slug, STORE=store.slug.upper(), sku=variant.sku),
        HTTP_HOST=label_host,
    )

    assert response.status_code == 302
    assert response.url == whatsapp_url(
        SHARED_NUMBER,
        "Hola Home, me interesa FRZ-00001-MAT",
    )


@pytest.mark.parametrize(
    "host", ["Q.BerlekGroup.com", f"{LABEL_HOST}:443", "Q.BerlekGroup.com:443"]
)
def test_the_label_host_matching_ignores_case_and_port(client, label_host, host):
    store = make_store()
    variant = make_variant(store)

    response = client.get(f"/{store.slug}/{variant.sku}", HTTP_HOST=host)

    assert response.status_code == 302


@pytest.mark.parametrize(
    "path",
    ["/admin/", "/admin", "/api/v1/health/live/", "/media/x", "/static/x"],
)
def test_the_label_host_serves_only_label_routes(client, label_host, path):
    make_store(slug="home", name="Home")

    response = client.get(path, HTTP_HOST=label_host)

    assert response.status_code == 404
    assert response["X-Robots-Tag"] == "noindex"
    body = response.content.decode()
    assert "Producto no disponible" in body
    assert "Django administration" not in body
    assert "Home" not in body
    assert "wa.me" not in body


def test_the_label_host_serves_collected_static_files(client, label_host, collected_static):
    manifest = json.loads((collected_static / "staticfiles.json").read_text(encoding="utf-8"))
    url = staticfiles_storage.url("admin/css/base.css")

    response = client.get(url, HTTP_HOST=label_host)

    assert manifest["paths"]["admin/css/base.css"] in url
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/css")


def test_another_host_never_answers_a_label_link(client, label_host):
    store = make_store()
    variant = make_variant(store)

    response = client.get(f"/{store.slug}/{variant.sku}", HTTP_HOST=OTHER_HOST)

    assert response.status_code == 404
    assert "wa.me" not in response.content.decode()


def test_the_admin_still_works_on_another_host(admin_client, label_host):
    response = admin_client.get("/admin/", HTTP_HOST=OTHER_HOST)

    assert response.status_code == 200


def test_the_api_still_works_on_another_host(client, label_host):
    response = client.get("/api/v1/health/live/", HTTP_HOST=OTHER_HOST)

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
