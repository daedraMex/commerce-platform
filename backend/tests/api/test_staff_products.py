from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.services import grant_membership
from apps.catalog.models import (
    Category,
    Design,
    Media,
    Product,
    ProductMedia,
    ProductVariant,
    Supplier,
)
from apps.shared.domain.exceptions import PermissionDeniedError
from apps.stores.models import Store
from tests.api.helpers import assert_problem_details
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

STAFF_PRODUCTS_URL = "/api/v1/staff/products/"
STAFF_PRODUCT_DETAIL_URL = "/api/v1/staff/products/{id}/"

SIZE_OPTION = [
    {
        "code": "size",
        "label": "Size",
        "values": [
            {
                "code": "IND",
                "label": "Individual",
                "width_cm": 110,
                "height_cm": 160,
            },
            {
                "code": "MAT",
                "label": "Matrimonial",
                "width_cm": 210,
                "height_cm": 160,
            },
            {
                "code": "KING",
                "label": "King",
                "width_cm": 220,
                "height_cm": 180,
            },
        ],
    }
]


@pytest.fixture
def home():
    return Store.objects.create(slug="home", name="Home")


@pytest.fixture
def anime():
    return Store.objects.create(slug="anime", name="Anime")


@pytest.fixture
def user():
    return get_user_model().objects.create_user(email="ana@example.com", password="s3cret-pass")


@pytest.fixture
def media_base_url(settings):
    settings.MEDIA_BASE_URL = "https://media.example.com"
    return settings.MEDIA_BASE_URL


def bearer(user):
    return f"Bearer {AccessToken.for_user(user)}"


def get_products(client, user, slug="home", **params):
    return client.get(
        STAFF_PRODUCTS_URL,
        params,
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=slug,
    )


def get_product(client, user, product_id, slug="home"):
    return client.get(
        STAFF_PRODUCT_DETAIL_URL.format(id=product_id),
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=slug,
    )


def publish_products(client, user, product_ids, *, slug="home", is_published=True):
    return client.post(
        "/api/v1/staff/products/publish/",
        {"product_ids": product_ids, "is_published": is_published},
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=slug,
    )


def make_category(store, *, name="Frazada", slug=None, sku_code="FRZ"):
    return Category.objects.create(
        store=store,
        section=ensure_section(store),
        name=name,
        slug=slug or f"{name.lower()}-{Category.objects.count()}",
        sku_code=sku_code,
        shape=Category.Shape.RECTANGLE,
        option_schema=SIZE_OPTION,
    )


def make_product(
    store,
    *,
    category=None,
    name="Frazada Térmica",
    slug=None,
    is_active=True,
    is_published=False,
):
    if category is None:
        category = Category.objects.filter(store=store).first() or make_category(store)
    supplier = Supplier.objects.filter(store=store).first() or Supplier.objects.create(
        store=store, name="Beka"
    )
    design = Design.objects.create(
        store=store,
        supplier=supplier,
        name="Térmica",
        supplier_design_name=f"TERMICA {Design.objects.count()}",
    )
    return Product.objects.create(
        store=store,
        category=category,
        design=design,
        name=name,
        slug=slug or f"product-{Product.objects.count()}",
        attributes={},
        is_active=is_active,
        is_published=is_published,
    )


def make_variant(product, *, option_values=None, price="499.00", is_active=True):
    return ProductVariant.objects.create(
        product=product,
        option_values={"size": "MAT"} if option_values is None else option_values,
        price=Decimal(price),
        cost=Decimal("200.00"),
        is_active=is_active,
    )


def make_media(store, *, key, content_hash, alt_text="A blanket", width=800, height=600):
    return Media.objects.create(
        store=store,
        storage_key=key,
        content_hash=content_hash,
        mime_type="image/jpeg",
        alt_text=alt_text,
        width=width,
        height=height,
    )


def add_image(product, store, *, role, key, content_hash, is_active=True):
    media = make_media(store, key=key, content_hash=content_hash)
    return ProductMedia.objects.create(
        product=product,
        media=media,
        role=role,
        is_active=is_active,
    )


def test_staff_products_are_store_scoped_and_list_only_active_products(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    home_product = make_product(home, name="Home product", slug="home-product")
    make_product(home, name="Retired product", slug="retired-product", is_active=False)
    make_product(anime, name="Anime product", slug="anime-product")

    response = get_products(client, user, "home")

    assert response.status_code == 200
    assert [item["slug"] for item in response.json()["results"]] == [home_product.slug]

    response = get_products(client, user, "home", include_inactive="true")

    assert response.status_code == 200
    assert [item["slug"] for item in response.json()["results"]] == [
        "home-product",
        "retired-product",
    ]
    assert "anime-product" not in response.content.decode()


def test_staff_products_require_catalog_manage(client, home, user):
    grant_membership(user=user, store=home, role_name="warehouse")
    make_product(home)

    response = get_products(client, user, "home")

    assert_problem_details(response, status=403, code="permission_denied")


def test_staff_products_reject_a_user_without_a_membership(client, home, user):
    make_product(home)

    response = get_products(client, user, "home")

    assert_problem_details(response, status=403, code="permission_denied")


def test_staff_products_require_authentication(client, home, user):
    make_product(home)

    response = client.get(STAFF_PRODUCTS_URL, HTTP_X_STORE="home")

    assert_problem_details(response, status=401, code="not_authenticated")


def test_staff_products_go_through_the_authorizer(client, home, user, override_authorizer):
    grant_membership(user=user, store=home, role_name="owner")
    make_product(home)

    class DenyingAuthorizer:
        def require(self, user_id, store, permission):
            raise PermissionDeniedError("You do not have permission to perform this action.")

    override_authorizer(DenyingAuthorizer())

    response = get_products(client, user, "home")

    assert_problem_details(response, status=403, code="permission_denied")


def test_staff_products_search_names_ignoring_case_and_accents(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_product(home, name="Frazada Térmica", slug="frazada-termica")
    make_product(home, name="Frazada Invierno", slug="frazada-invierno")
    make_product(home, name="Almohada", slug="almohada")

    response = get_products(client, user, "home", search="frazada termica")

    assert [item["slug"] for item in response.json()["results"]] == ["frazada-termica"]

    response = get_products(client, user, "home", search="FRAZADA TÉRMICA")

    assert [item["slug"] for item in response.json()["results"]] == ["frazada-termica"]


def test_staff_products_filter_by_category_slug(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    frazada = make_category(home, name="Frazada", slug="frazada")
    almohada = make_category(home, name="Almohada", slug="almohada", sku_code="ALM")
    make_product(home, category=frazada, name="Frazada product", slug="frazada-product")
    make_product(home, category=almohada, name="Almohada product", slug="almohada-product")

    response = get_products(client, user, "home", category="almohada")

    assert [item["slug"] for item in response.json()["results"]] == ["almohada-product"]


def test_needs_main_image_considers_only_active_main_images(client, home, user, media_base_url):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_product(home, name="No image", slug="no-image")
    retired_main = make_product(home, name="Retired main", slug="retired-main")
    gallery_only = make_product(home, name="Gallery only", slug="gallery-only")
    with_main = make_product(home, name="With main", slug="with-main")

    add_image(
        retired_main,
        home,
        role=ProductMedia.Role.MAIN,
        key="stores/1/media/retired-main.jpg",
        content_hash="retired-main",
        is_active=False,
    )
    add_image(
        gallery_only,
        home,
        role=ProductMedia.Role.GALLERY,
        key="stores/1/media/gallery-only.jpg",
        content_hash="gallery-only",
    )
    add_image(
        with_main,
        home,
        role=ProductMedia.Role.MAIN,
        key="stores/1/media/with-main.jpg",
        content_hash="with-main",
    )

    response = get_products(client, user, "home", needs_main_image="true")

    assert [item["slug"] for item in response.json()["results"]] == [
        "gallery-only",
        "no-image",
        "retired-main",
    ]
    assert all(item["needs_main_image"] is True for item in response.json()["results"])

    response = get_products(client, user, "home", needs_main_image="false")

    assert [item["slug"] for item in response.json()["results"]] == ["with-main"]


def test_staff_products_return_the_active_main_image_and_its_renditions(
    client, home, user, media_base_url
):
    grant_membership(user=user, store=home, role_name="content_editor")
    product = make_product(home, name="Frazada Térmica", slug="frazada-termica")
    add_image(
        product,
        home,
        role=ProductMedia.Role.MAIN,
        key="stores/1/media/main.jpg",
        content_hash="main",
    )
    add_image(
        product,
        home,
        role=ProductMedia.Role.GALLERY,
        key="stores/1/media/gallery.jpg",
        content_hash="gallery",
    )

    response = get_products(client, user, "home")

    assert response.json()["results"] == [
        {
            "id": product.id,
            "name": "Frazada Térmica",
            "slug": "frazada-termica",
            "category": {"name": product.category.name, "slug": product.category.slug},
            "section": {"name": "General", "slug": "general"},
            "is_active": True,
            "is_published": False,
            "needs_main_image": False,
            "main_image": {
                "url": "https://media.example.com/stores/1/media/main.jpg",
                "thumbnail_url": (
                    "https://media.example.com/stores/1/media/renditions/main-320w-v1.webp"
                ),
                "medium_url": (
                    "https://media.example.com/stores/1/media/renditions/main-800w-v1.webp"
                ),
                "role": "main",
                "position": 1,
                "alt_text": "A blanket",
                "width": 800,
                "height": 600,
                "variant": None,
            },
        }
    ]


def test_staff_products_include_inactive_products_only_when_asked(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_product(home, name="Active product", slug="active-product")
    make_product(home, name="Retired product", slug="retired-product", is_active=False)

    default = get_products(client, user, "home")
    assert [item["slug"] for item in default.json()["results"]] == ["active-product"]

    response = get_products(client, user, "home", include_inactive="true")

    assert response.status_code == 200
    body = response.json()
    assert [item["slug"] for item in body["results"]] == [
        "active-product",
        "retired-product",
    ]
    assert {item["slug"]: item["is_active"] for item in body["results"]} == {
        "active-product": True,
        "retired-product": False,
    }


def test_staff_products_reject_an_invalid_include_inactive_value(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_product(home)

    response = get_products(client, user, "home", include_inactive="maybe")

    assert response.status_code == 400


def test_staff_products_ignore_a_retired_main_image(client, home, user, media_base_url):
    grant_membership(user=user, store=home, role_name="content_editor")
    product = make_product(home, name="Frazada Térmica", slug="frazada-termica")
    add_image(
        product,
        home,
        role=ProductMedia.Role.MAIN,
        key="stores/1/media/retired-main.jpg",
        content_hash="retired-main",
        is_active=False,
    )

    response = get_products(client, user, "home")

    item = response.json()["results"][0]
    assert item["needs_main_image"] is True
    assert item["main_image"] is None
    assert "retired-main" not in response.content.decode()


def test_staff_product_main_images_never_come_from_another_store(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    product = make_product(home, name="Home product", slug="home-product")
    other_media = make_media(anime, key="stores/2/media/anime.jpg", content_hash="anime")

    # The model refuses cross-store links; a stored row must never leak either.
    with pytest.raises(ValidationError):
        ProductMedia.objects.create(product=product, media=other_media)

    response = get_products(client, user, "home")

    assert "stores/2/media/anime.jpg" not in response.content.decode()


def test_staff_products_are_paginated(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    for index in range(3):
        make_product(home, name=f"Product {index}", slug=f"product-{index}")

    response = get_products(client, user, "home", page_size=2)

    body = response.json()
    assert body["count"] == 3
    assert body["next"] is not None
    assert [item["slug"] for item in body["results"]] == ["product-0", "product-1"]


def test_staff_product_detail_returns_the_product_and_its_active_variants(
    client, home, user, media_base_url
):
    grant_membership(user=user, store=home, role_name="content_editor")
    product = make_product(home, name="Frazada Térmica", slug="frazada-termica")
    add_image(
        product,
        home,
        role=ProductMedia.Role.MAIN,
        key="stores/1/media/main.jpg",
        content_hash="main",
    )
    make_variant(product, option_values={"size": "IND"}, price="399.00")
    make_variant(product, option_values={"size": "MAT"}, price="499.00")
    make_variant(
        product,
        option_values={"size": "KING"},
        price="299.00",
        is_active=False,
    )

    detail = get_product(client, user, product.id)

    assert detail.status_code == 200
    body = detail.json()
    assert body["is_active"] is True
    assert body["main_image"]["url"] == "https://media.example.com/stores/1/media/main.jpg"
    assert body["description"] == ""
    assert body["attributes"] == []
    assert [
        (variant["sku"], variant["price"], variant["option_values"], variant["is_active"])
        for variant in body["variants"]
    ] == [
        ("FRZ-00001-IND", "399.00", {"size": "IND"}, True),
        ("FRZ-00001-MAT", "499.00", {"size": "MAT"}, True),
    ]
    assert all(variant["id"] for variant in body["variants"])


def test_staff_product_detail_returns_an_inactive_product_when_asked(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    product = make_product(home, name="Retired Product", slug="retired-product", is_active=False)

    response = client.get(
        STAFF_PRODUCT_DETAIL_URL.format(id=product.id),
        {"include_inactive": "true"},
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE="home",
    )

    assert response.status_code == 200
    assert response.json()["slug"] == "retired-product"
    assert response.json()["is_active"] is False


def test_staff_product_detail_returns_404_for_another_stores_product_without_leaking(
    client, home, anime, user
):
    grant_membership(user=user, store=home, role_name="content_editor")
    other = make_product(anime, name="Secret Anime Product", slug="secret-anime-product")

    response = get_product(client, user, other.id, "home")

    assert_problem_details(response, status=404, code="not_found")
    assert "Secret Anime Product" not in response.content.decode()
    assert "secret-anime-product" not in response.content.decode()


def test_staff_product_detail_returns_404_for_an_inactive_product(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    product = make_product(home, name="Retired Product", slug="retired-product", is_active=False)

    response = get_product(client, user, product.id)

    assert_problem_details(response, status=404, code="not_found")
    assert "Retired Product" not in response.content.decode()


def test_staff_product_detail_returns_404_for_an_unknown_id(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")

    response = get_product(client, user, 999999)

    assert_problem_details(response, status=404, code="not_found")


def test_staff_product_detail_requires_the_store_header(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    product = make_product(home)

    response = client.get(
        STAFF_PRODUCT_DETAIL_URL.format(id=product.id),
        HTTP_AUTHORIZATION=bearer(user),
    )

    assert_problem_details(response, status=400, code="store_header_missing")


def test_staff_product_detail_requires_catalog_manage(client, home, user):
    grant_membership(user=user, store=home, role_name="warehouse")
    product = make_product(home)

    response = get_product(client, user, product.id)

    assert_problem_details(response, status=403, code="permission_denied")


def test_staff_products_show_published_and_unpublished_products(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_product(home, name="Published product", slug="published-product", is_published=True)
    make_product(home, name="Hidden product", slug="hidden-product", is_published=False)

    response = get_products(client, user, "home")

    assert response.status_code == 200
    assert {item["slug"]: item["is_published"] for item in response.json()["results"]} == {
        "published-product": True,
        "hidden-product": False,
    }


def test_staff_publishes_several_products_in_one_action(client, home, user, media_base_url):
    grant_membership(user=user, store=home, role_name="content_editor")
    first = make_product(home, name="First", slug="first")
    second = make_product(home, name="Second", slug="second")
    hidden = make_product(home, name="Hidden", slug="hidden")
    add_image(
        first,
        home,
        role=ProductMedia.Role.MAIN,
        key="stores/1/media/first.jpg",
        content_hash="first",
    )
    add_image(
        second,
        home,
        role=ProductMedia.Role.MAIN,
        key="stores/1/media/second.jpg",
        content_hash="second",
    )

    response = publish_products(client, user, [first.id, second.id])

    assert response.status_code == 200
    assert [item["slug"] for item in response.json()] == ["first", "second"]
    assert all(item["is_published"] is True for item in response.json())
    first.refresh_from_db()
    second.refresh_from_db()
    hidden.refresh_from_db()
    assert first.is_published is True
    assert second.is_published is True
    assert hidden.is_published is False


def test_staff_publish_rejects_the_whole_action_without_an_approved_cover(
    client, home, user, media_base_url
):
    grant_membership(user=user, store=home, role_name="content_editor")
    covered = make_product(home, name="Covered", slug="covered")
    uncovered = make_product(home, name="Uncovered", slug="uncovered")
    add_image(
        covered,
        home,
        role=ProductMedia.Role.MAIN,
        key="stores/1/media/covered.jpg",
        content_hash="covered",
    )

    response = publish_products(client, user, [covered.id, uncovered.id])

    assert_problem_details(response, status=400, code="validation_error")
    covered.refresh_from_db()
    uncovered.refresh_from_db()
    assert covered.is_published is False
    assert uncovered.is_published is False


def test_staff_can_unpublish_products_without_a_cover(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    product = make_product(home, name="Published", slug="published", is_published=True)

    response = publish_products(client, user, [product.id], is_published=False)

    assert response.status_code == 200
    assert response.json()[0]["is_published"] is False
    product.refresh_from_db()
    assert product.is_published is False


def test_staff_publish_is_store_scoped(client, home, anime, user, media_base_url):
    grant_membership(user=user, store=home, role_name="content_editor")
    other = make_product(anime, name="Anime product", slug="anime-product")
    add_image(
        other,
        anime,
        role=ProductMedia.Role.MAIN,
        key="stores/2/media/anime.jpg",
        content_hash="anime",
    )

    response = publish_products(client, user, [other.id], slug="home")

    assert_problem_details(response, status=404, code="not_found")
    other.refresh_from_db()
    assert other.is_published is False


def test_staff_edit_can_publish_only_with_an_approved_cover(client, home, user, media_base_url):
    grant_membership(user=user, store=home, role_name="content_editor")
    covered = make_product(home, name="Covered", slug="covered")
    uncovered = make_product(home, name="Uncovered", slug="uncovered")
    add_image(
        covered,
        home,
        role=ProductMedia.Role.MAIN,
        key="stores/1/media/covered.jpg",
        content_hash="covered",
    )

    published = client.patch(
        STAFF_PRODUCT_DETAIL_URL.format(id=covered.id),
        {"is_published": True},
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE="home",
    )
    rejected = client.patch(
        STAFF_PRODUCT_DETAIL_URL.format(id=uncovered.id),
        {"is_published": True},
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE="home",
    )

    assert published.status_code == 200
    assert published.json()["is_published"] is True
    assert_problem_details(rejected, status=400, code="validation_error")
    covered.refresh_from_db()
    uncovered.refresh_from_db()
    assert covered.is_published is True
    assert uncovered.is_published is False
