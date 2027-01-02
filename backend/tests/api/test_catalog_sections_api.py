from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.catalog.models import (
    Category,
    Collection,
    CollectionProduct,
    Product,
    ProductVariant,
    Section,
)
from apps.stores.models import Store
from tests.api.helpers import assert_problem_details

pytestmark = pytest.mark.django_db

STORE_URL = "/api/v1/catalog/store/"
SECTIONS_URL = "/api/v1/catalog/sections/"
PRODUCTS_URL = "/api/v1/catalog/products/"
CATEGORIES_URL = "/api/v1/catalog/categories/"
VARIANTS_URL = "/api/v1/catalog/variants/"


@pytest.fixture
def home():
    return Store.objects.create(slug="home", name="Home")


@pytest.fixture
def anime():
    return Store.objects.create(slug="anime", name="Anime")


def make_section(store, *, slug="kawaii", name="Kawaii", **extra):
    return Section.objects.create(store=store, slug=slug, name=name, **extra)


def make_category(store, section, *, slug=None, name="Frazada", sku_code="FRZ", is_active=True):
    return Category.objects.create(
        store=store,
        section=section,
        name=name,
        slug=slug or name.lower().replace(" ", "-"),
        sku_code=sku_code,
        shape=Category.Shape.RECTANGLE,
        option_schema=[],
        attribute_schema=[],
        is_active=is_active,
    )


def make_product(
    store,
    category,
    *,
    name,
    is_active=True,
    is_published=True,
):
    return Product.objects.create(
        store=store,
        category=category,
        name=name,
        attributes={},
        is_active=is_active,
        is_published=is_published,
    )


def make_variant(product, *, sku=None, is_active=True):
    return ProductVariant.objects.create(
        product=product,
        sku=sku or f"SKU-{product.pk or Product.objects.count() + 1}",
        option_values={},
        price=Decimal("100.00"),
        cost=Decimal("50.00"),
        is_active=is_active,
    )


def unique_sku_code(store):
    number = Category.objects.filter(store=store).count()
    return "".join(chr(65 + (number // (26**index)) % 26) for index in range(3))


def make_visible_product(store, section, *, name, **extra):
    sku_code = unique_sku_code(store)
    category = make_category(store, section, name=f"{name} category", sku_code=sku_code)
    product = make_product(store, category, name=name, **extra)
    make_variant(product, sku=f"{sku_code}-00001")
    return product


def detail_url(section):
    return f"{SECTIONS_URL}{section.slug}/"


def brand_payload(section):
    return {
        "name": section.name,
        "slug": section.slug,
        "description": section.description,
        "logo_url": section.logo_url,
        "brand_colors": section.brand_colors,
        "tiktok_url": section.tiktok_url,
        "instagram_url": section.instagram_url,
    }


def test_store_profile_returns_the_store_data_and_its_own_whatsapp_number(client, home, anime):
    home.whatsapp_number = "+52 1 55 1234 5678"
    home.save()
    anime.whatsapp_number = "5215522222222"
    anime.save()

    response = client.get(STORE_URL, HTTP_X_STORE="home")

    assert response.status_code == 200
    assert response.json() == {
        "name": "Home",
        "slug": "home",
        "whatsapp_number": "5215512345678",
    }
    assert "5522222222" not in response.content.decode()

    other = client.get(STORE_URL, HTTP_X_STORE="anime")
    assert other.json()["whatsapp_number"] == "5215522222222"


def test_store_profile_falls_back_to_the_shared_whatsapp_number(client, home, settings):
    settings.LABEL_WHATSAPP_NUMBER = "5215599999999"

    response = client.get(STORE_URL, HTTP_X_STORE="home")

    assert response.json()["whatsapp_number"] == "5215599999999"


def test_store_profile_whatsapp_number_is_null_when_not_configured(client, home, settings):
    settings.LABEL_WHATSAPP_NUMBER = ""

    response = client.get(STORE_URL, HTTP_X_STORE="home")

    assert response.status_code == 200
    assert response.json()["whatsapp_number"] is None


def test_store_profile_reports_the_store_header_errors(client, home):
    assert_problem_details(client.get(STORE_URL), status=400, code="store_header_missing")
    assert_problem_details(
        client.get(STORE_URL, HTTP_X_STORE="Not A Slug"),
        status=400,
        code="store_header_invalid",
    )
    assert_problem_details(
        client.get(STORE_URL, HTTP_X_STORE="missing"),
        status=400,
        code="store_not_found",
    )


def test_public_sections_lists_only_visible_sections_with_brand_data(client, home):
    kawaii = make_section(
        home,
        slug="kawaii",
        name="Kawaii",
        description="Stationery, stickers and notebooks.",
        logo_url="https://media.example.com/brands/kawaii.png",
        brand_colors={"primary": "#ff8fb1", "accent": "#fff0f5"},
        tiktok_url="https://www.tiktok.com/@kawaii",
        instagram_url="https://www.instagram.com/kawaii",
    )
    make_visible_product(home, kawaii, name="Notebook")

    empty = make_section(home, slug="kitsune", name="Kitsune")
    assert empty.pk is not None

    draft_only = make_section(home, slug="charmy", name="Charmy")
    draft_product = make_product(
        home,
        make_category(home, draft_only, name="Keychain", sku_code="KEY"),
        name="Draft keychain",
        is_published=False,
    )
    make_variant(draft_product, sku="KEY-00001")

    retired = make_section(home, slug="retired", name="Retired")
    make_visible_product(home, retired, name="Retired product")
    retired.is_active = False
    retired.save()

    inactive_category_section = make_section(home, slug="pamika", name="Pamika")
    inactive_category = make_category(
        home,
        inactive_category_section,
        name="Toy",
        sku_code="TOY",
        is_active=False,
    )
    inactive_product = make_product(home, inactive_category, name="Hidden category product")
    make_variant(inactive_product, sku="TOY-00001")

    no_variant_section = make_section(home, slug="abrigadita", name="Abrigadita")
    no_active_variant_category = make_category(
        home, no_variant_section, name="Blanket", sku_code="BLK"
    )
    no_active_variant = make_product(home, no_active_variant_category, name="Blanket")
    make_variant(no_active_variant, sku="BLK-00001", is_active=False)

    all_hidden_category_section = make_section(home, slug="hidden", name="Hidden")
    empty_category = make_category(home, all_hidden_category_section, name="Empty", sku_code="EMP")
    assert empty_category.pk is not None

    response = client.get(SECTIONS_URL, HTTP_X_STORE="home")

    assert response.status_code == 200
    assert response.json() == [brand_payload(kawaii)]


def test_public_sections_is_store_scoped_and_hides_another_stores_sections(client, home, anime):
    home_section = make_section(home, slug="kawaii", name="Home Kawaii")
    make_visible_product(home, home_section, name="Home notebook")
    anime_section = make_section(anime, slug="kawaii", name="Anime Kawaii")
    make_visible_product(anime, anime_section, name="Anime notebook")
    anime_only_section = make_section(anime, slug="kitsune", name="Anime Kitsune")
    make_visible_product(anime, anime_only_section, name="Anime figure")

    home_response = client.get(SECTIONS_URL, HTTP_X_STORE="home")
    anime_response = client.get(SECTIONS_URL, HTTP_X_STORE="anime")

    assert [section["name"] for section in home_response.json()] == ["Home Kawaii"]
    assert [section["name"] for section in anime_response.json()] == [
        "Anime Kawaii",
        "Anime Kitsune",
    ]
    assert "Anime" not in home_response.content.decode()


def test_public_sections_report_the_store_header_errors(client):
    assert_problem_details(client.get(SECTIONS_URL), status=400, code="store_header_missing")
    assert_problem_details(
        client.get(SECTIONS_URL, HTTP_X_STORE="Not A Slug"),
        status=400,
        code="store_header_invalid",
    )
    assert_problem_details(
        client.get(SECTIONS_URL, HTTP_X_STORE="missing"),
        status=400,
        code="store_not_found",
    )


def test_section_detail_returns_brand_data_and_only_visible_collections(client, home):
    kawaii = make_section(
        home,
        slug="kawaii",
        name="Kawaii",
        description="Stationery.",
        brand_colors={"primary": "#ff8fb1"},
        instagram_url="https://www.instagram.com/kawaii",
    )
    visible = make_visible_product(home, kawaii, name="Notebook")
    hidden_product = make_product(
        home,
        make_category(home, kawaii, name="Sticker", sku_code="STK"),
        name="Hidden sticker",
        is_published=False,
    )
    make_variant(hidden_product, sku="STK-00001")

    kitsune = make_section(home, slug="kitsune", name="Kitsune")
    kitsune_product = make_visible_product(home, kitsune, name="Figure")

    halloween = Collection.objects.create(store=home, name="Halloween 2026", description="Fun.")
    CollectionProduct.objects.create(collection=halloween, product=visible, position=1)
    hidden_member = Collection.objects.create(store=home, name="Hidden member")
    CollectionProduct.objects.create(collection=hidden_member, product=hidden_product, position=1)

    kitsune_only = Collection.objects.create(store=home, name="Kitsune only")
    CollectionProduct.objects.create(collection=kitsune_only, product=kitsune_product, position=1)

    inactive = Collection.objects.create(store=home, name="Retired", is_active=False)
    CollectionProduct.objects.create(collection=inactive, product=visible, position=1)

    response = client.get(detail_url(kawaii), HTTP_X_STORE="home")

    assert response.status_code == 200
    assert response.json() == {
        **brand_payload(kawaii),
        "collections": [
            {
                "name": "Halloween 2026",
                "slug": "halloween-2026",
                "description": "Fun.",
            }
        ],
    }
    assert "products" not in response.json()
    assert "Hidden sticker" not in response.content.decode()
    assert "Figure" not in response.content.decode()


def test_section_detail_has_no_products_and_section_filter_lists_them_paginated(
    client, home, anime
):
    kawaii = make_section(home, slug="kawaii", name="Kawaii")
    older = make_visible_product(home, kawaii, name="Pink notebook")
    newer = make_visible_product(home, kawaii, name="Sticker sheet")
    kitsune = make_section(home, slug="kitsune", name="Kitsune")
    make_visible_product(home, kitsune, name="Anime figure")
    unpublished = make_product(
        home,
        make_category(home, kawaii, name="Draft", sku_code="STK"),
        name="Draft sticker",
        is_published=False,
    )
    make_variant(unpublished, sku="STK-00001")
    anime_kawaii = make_section(anime, slug="kawaii", name="Anime Kawaii")
    make_visible_product(anime, anime_kawaii, name="Anime notebook")

    now = timezone.now()
    Product.objects.filter(pk=older.pk).update(created_at=now - timedelta(hours=1))
    Product.objects.filter(pk=newer.pk).update(created_at=now)

    detail = client.get(detail_url(kawaii), HTTP_X_STORE="home")
    assert detail.status_code == 200
    assert "products" not in detail.json()

    response = client.get(PRODUCTS_URL, {"section": "kawaii"}, HTTP_X_STORE="home")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 2
    assert [item["slug"] for item in body["results"]] == [newer.slug, older.slug]
    assert body["results"][0]["section"] == {"name": "Kawaii", "slug": "kawaii"}
    assert "Anime figure" not in response.content.decode()
    assert "Anime notebook" not in response.content.decode()
    assert "Draft sticker" not in response.content.decode()


def test_section_detail_returns_not_found_for_inactive_empty_or_unknown_sections(client, home):
    inactive = make_section(home, slug="retired", name="Retired")
    make_visible_product(home, inactive, name="Retired product")
    inactive.is_active = False
    inactive.save()
    empty = make_section(home, slug="empty", name="Empty")
    assert empty.pk is not None
    hidden_only = make_section(home, slug="hidden-only", name="Hidden only")
    product = make_product(
        home,
        make_category(home, hidden_only, name="Hidden", sku_code="HID"),
        name="Hidden product",
    )
    make_variant(product, sku="HID-00001", is_active=False)

    for slug in ("retired", "empty", "hidden-only", "unknown"):
        assert_problem_details(
            client.get(f"{SECTIONS_URL}{slug}/", HTTP_X_STORE="home"),
            status=404,
            code="not_found",
        )


def test_section_detail_never_returns_another_stores_section(client, home, anime):
    anime_section = make_section(anime, slug="kawaii", name="Anime Kawaii")
    make_visible_product(anime, anime_section, name="Anime notebook")
    home_section = make_section(home, slug="home-kawaii", name="Home Kawaii")
    make_visible_product(home, home_section, name="Home notebook")

    assert_problem_details(
        client.get(f"{SECTIONS_URL}kawaii/", HTTP_X_STORE="home"),
        status=404,
        code="not_found",
    )


def test_section_detail_reports_the_store_header_errors(client, home):
    section = make_section(home)
    make_visible_product(home, section, name="Notebook")

    assert_problem_details(client.get(detail_url(section)), status=400, code="store_header_missing")
    assert_problem_details(
        client.get(detail_url(section), HTTP_X_STORE="Not A Slug"),
        status=400,
        code="store_header_invalid",
    )
    assert_problem_details(
        client.get(detail_url(section), HTTP_X_STORE="missing"),
        status=400,
        code="store_not_found",
    )


def test_public_products_include_the_section_summary_and_section_filter(client, home):
    kawaii = make_section(home, slug="kawaii", name="Kawaii")
    kitsune = make_section(home, slug="kitsune", name="Kitsune")
    notebook = make_visible_product(home, kawaii, name="Notebook")
    figure = make_visible_product(home, kitsune, name="Figure")

    filtered = client.get(PRODUCTS_URL, {"section": "kawaii"}, HTTP_X_STORE="home")
    assert filtered.status_code == 200
    assert [item["slug"] for item in filtered.json()["results"]] == [notebook.slug]
    assert filtered.json()["results"][0]["section"] == {"name": "Kawaii", "slug": "kawaii"}

    detail = client.get(f"{PRODUCTS_URL}{figure.slug}/", HTTP_X_STORE="home")
    assert detail.json()["section"] == {"name": "Kitsune", "slug": "kitsune"}

    variant = client.get(f"{VARIANTS_URL}{figure.variants.get().sku}/", HTTP_X_STORE="home")
    assert variant.status_code == 200
    assert variant.json()["product"]["section"] == {"name": "Kitsune", "slug": "kitsune"}


def test_product_section_filter_combines_with_search_and_hides_inactive_sections(client, home):
    kawaii = make_section(home, slug="kawaii", name="Kawaii")
    kitsune = make_section(home, slug="kitsune", name="Kitsune")
    notebook = make_visible_product(home, kawaii, name="Kawaii Notebook")
    make_visible_product(home, kawaii, name="Kawaii Pen")
    make_visible_product(home, kitsune, name="Kitsune Notebook")

    response = client.get(
        PRODUCTS_URL,
        {"section": "kawaii", "search": "notebook"},
        HTTP_X_STORE="home",
    )

    assert [item["slug"] for item in response.json()["results"]] == [notebook.slug]

    unknown = client.get(PRODUCTS_URL, {"section": "missing"}, HTTP_X_STORE="home")
    assert unknown.status_code == 200
    assert unknown.json()["results"] == []

    kitsune.is_active = False
    kitsune.save()
    inactive = client.get(PRODUCTS_URL, {"section": "kitsune"}, HTTP_X_STORE="home")
    assert inactive.status_code == 200
    assert inactive.json()["results"] == []


def test_products_in_an_inactive_section_are_hidden_from_the_public_catalog(client, home):
    active = make_section(home, slug="kawaii", name="Kawaii")
    inactive = make_section(home, slug="retired", name="Retired")
    visible = make_visible_product(home, active, name="Visible notebook")
    hidden = make_visible_product(home, inactive, name="Hidden notebook")
    hidden_category = hidden.category
    inactive.is_active = False
    inactive.save()

    products = client.get(PRODUCTS_URL, HTTP_X_STORE="home")
    detail = client.get(f"{PRODUCTS_URL}{hidden.slug}/", HTTP_X_STORE="home")
    categories = client.get(CATEGORIES_URL, HTTP_X_STORE="home")

    assert [item["slug"] for item in products.json()["results"]] == [visible.slug]
    assert_problem_details(detail, status=404, code="not_found")
    assert [category["slug"] for category in categories.json()] == [visible.category.slug]
    assert hidden_category.slug not in [category["slug"] for category in categories.json()]


def test_public_catalog_data_never_leaks_between_stores(client, home, anime):
    home_section = make_section(home, slug="kawaii", name="Home Kawaii")
    home_product = make_visible_product(home, home_section, name="Home notebook")
    anime_section = make_section(anime, slug="kawaii", name="Anime Kawaii")
    anime_product = make_visible_product(anime, anime_section, name="Anime notebook")

    sections = client.get(SECTIONS_URL, HTTP_X_STORE="home")
    section_detail = client.get(detail_url(home_section), HTTP_X_STORE="home")
    products = client.get(PRODUCTS_URL, HTTP_X_STORE="home")
    anime_detail = client.get(f"{PRODUCTS_URL}{anime_product.slug}/", HTTP_X_STORE="home")
    profile = client.get(STORE_URL, HTTP_X_STORE="home")

    assert "Anime" not in sections.content.decode()
    assert section_detail.json()["slug"] == "kawaii"
    assert "products" not in section_detail.json()
    assert "Anime notebook" not in section_detail.content.decode()
    section_products = client.get(PRODUCTS_URL, {"section": "kawaii"}, HTTP_X_STORE="home")
    assert [item["slug"] for item in section_products.json()["results"]] == [home_product.slug]
    assert "Anime notebook" not in section_products.content.decode()
    assert "Anime notebook" not in products.content.decode()
    assert "Home notebook" in products.content.decode()
    assert_problem_details(anime_detail, status=404, code="not_found")
    assert profile.json()["slug"] == "home"
    assert home_product.slug in products.content.decode()
    assert "anime" not in profile.content.decode()
