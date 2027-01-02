import pytest
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.services import grant_membership
from apps.catalog.models import Category, Product, ProductVariant, Section
from apps.shared.domain.exceptions import PermissionDeniedError
from apps.stores.models import Store
from tests.api.helpers import assert_problem_details

pytestmark = pytest.mark.django_db

SECTIONS_URL = "/api/v1/staff/sections/"
CATEGORIES_URL = "/api/v1/staff/categories/"
CATEGORY_DETAIL_URL = "/api/v1/staff/categories/{id}/"
PRODUCTS_URL = "/api/v1/staff/products/"
PRODUCT_DETAIL_URL = "/api/v1/staff/products/{id}/"


@pytest.fixture
def home():
    return Store.objects.create(slug="home", name="Home")


@pytest.fixture
def anime():
    return Store.objects.create(slug="anime", name="Anime")


@pytest.fixture
def user():
    return get_user_model().objects.create_user(email="ana@example.com", password="s3cret-pass")


def bearer(user):
    return f"Bearer {AccessToken.for_user(user)}"


def auth_headers(user, store="home"):
    return {
        "HTTP_AUTHORIZATION": bearer(user),
        "HTTP_X_STORE": store,
    }


def make_section(store, *, slug="kawaii", name="Kawaii", **extra):
    return Section.objects.create(store=store, slug=slug, name=name, **extra)


def make_category(store, section, *, slug="frazada", name="Frazada", sku_code="FRZ"):
    return Category.objects.create(
        store=store,
        section=section,
        name=name,
        slug=slug,
        sku_code=sku_code,
        shape=Category.Shape.RECTANGLE,
        option_schema=[],
        attribute_schema=[],
    )


def make_product(store, category, *, name="Frazada", slug="frazada-product"):
    return Product.objects.create(
        store=store,
        category=category,
        name=name,
        slug=slug,
        attributes={},
    )


def category_body(**overrides):
    body = {
        "name": "Almohada",
        "section": "kawaii",
        "sku_code": "ALM",
        "shape": "rectangle",
        "label_format": "standard_2x1",
        "options": [],
        "attributes": [],
    }
    body.update(overrides)
    return body


def get_sections(client, user, store="home"):
    return client.get(SECTIONS_URL, **auth_headers(user, store))


def post_category(client, user, body, store="home"):
    return client.post(
        CATEGORIES_URL,
        body,
        content_type="application/json",
        **auth_headers(user, store),
    )


def patch_category(client, user, category_id, body, store="home"):
    return client.patch(
        CATEGORY_DETAIL_URL.format(id=category_id),
        body,
        content_type="application/json",
        **auth_headers(user, store),
    )


def get_products(client, user, store="home", **params):
    return client.get(PRODUCTS_URL, params, **auth_headers(user, store))


def get_product(client, user, product_id, store="home"):
    return client.get(PRODUCT_DETAIL_URL.format(id=product_id), **auth_headers(user, store))


def test_staff_sections_list_feeds_the_category_selector_store_scoped(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_section(
        home,
        slug="kawaii",
        name="Kawaii",
        description="Stationery.",
        logo_url="https://media.example.com/kawaii.png",
        brand_colors={"primary": "#ff8fb1"},
        tiktok_url="https://www.tiktok.com/@kawaii",
        instagram_url="https://www.instagram.com/kawaii",
    )
    make_section(home, slug="retired", name="Retired", is_active=False)
    make_section(anime, slug="secret", name="Secret")

    response = get_sections(client, user)

    assert response.status_code == 200
    assert response.json() == [
        {
            "name": "Kawaii",
            "slug": "kawaii",
            "description": "Stationery.",
            "logo_url": "https://media.example.com/kawaii.png",
            "brand_colors": {"primary": "#ff8fb1"},
            "tiktok_url": "https://www.tiktok.com/@kawaii",
            "instagram_url": "https://www.instagram.com/kawaii",
            "is_active": True,
        },
        {
            "name": "Retired",
            "slug": "retired",
            "description": "",
            "logo_url": None,
            "brand_colors": {},
            "tiktok_url": None,
            "instagram_url": None,
            "is_active": False,
        },
    ]
    assert "Secret" not in response.content.decode()


def test_staff_sections_require_header_authentication_and_catalog_manage(client, home, user):
    section = make_section(home)
    grant_membership(user=user, store=home, role_name="warehouse")

    assert_problem_details(
        client.get(SECTIONS_URL, HTTP_X_STORE="home"),
        status=401,
        code="not_authenticated",
    )
    assert_problem_details(
        client.get(SECTIONS_URL, HTTP_AUTHORIZATION=bearer(user)),
        status=400,
        code="store_header_missing",
    )
    assert_problem_details(
        get_sections(client, user),
        status=403,
        code="permission_denied",
    )
    assert section.pk is not None


def test_staff_sections_go_through_the_authorizer(client, home, user, override_authorizer):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_section(home)

    class DenyingAuthorizer:
        def require(self, user_id, store, permission):
            raise PermissionDeniedError("You do not have permission to perform this action.")

    override_authorizer(DenyingAuthorizer())

    assert_problem_details(get_sections(client, user), status=403, code="permission_denied")


def test_staff_categories_include_their_section_summary(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    section = make_section(home, slug="kawaii", name="Kawaii")
    make_category(home, section)

    response = client.get(CATEGORIES_URL, **auth_headers(user))

    assert response.status_code == 200
    assert response.json()[0]["section"] == {"name": "Kawaii", "slug": "kawaii"}


def test_staff_creates_a_category_in_an_active_section_of_its_store(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    make_section(home, slug="kawaii", name="Kawaii")

    response = post_category(client, user, category_body())

    assert response.status_code == 201
    body = response.json()
    assert body["section"] == {"name": "Kawaii", "slug": "kawaii"}
    category = Category.objects.get(store=home, slug="almohada")
    assert category.section.slug == "kawaii"


def test_staff_category_create_rejects_unknown_inactive_or_other_store_sections(
    client, home, anime, user
):
    grant_membership(user=user, store=home, role_name="owner")
    make_section(home, slug="retired", name="Retired", is_active=False)
    make_section(anime, slug="kawaii", name="Kawaii")

    for section in ("missing", "retired"):
        response = post_category(client, user, category_body(section=section))
        assert_problem_details(response, status=400, code="validation_error")

    other_store = make_section(
        Store.objects.create(slug="other", name="Other"), slug="kawaii-other", name="Other"
    )
    response = post_category(client, user, category_body(section="kawaii-other"))
    assert_problem_details(response, status=400, code="validation_error")
    assert other_store.pk is not None
    assert not Category.objects.filter(store=home).exists()


def test_staff_patch_moves_a_category_and_its_products_follow_with_unchanged_skus(
    client, home, user
):
    grant_membership(user=user, store=home, role_name="owner")
    kawaii = make_section(home, slug="kawaii", name="Kawaii")
    kitsune = make_section(home, slug="kitsune", name="Kitsune")
    category = make_category(home, kawaii)
    product = make_product(home, category)
    variant = ProductVariant.objects.create(
        product=product,
        sku="FRZ-00001-IND",
        option_values={},
        price="199.00",
        cost="80.00",
    )

    response = patch_category(
        client, user, category.id, {"name": "Frazada Nueva", "section": "kitsune"}
    )

    assert response.status_code == 200
    assert response.json()["section"] == {"name": "Kitsune", "slug": "kitsune"}
    category.refresh_from_db()
    product.refresh_from_db()
    variant.refresh_from_db()
    assert category.name == "Frazada Nueva"
    assert category.section == kitsune
    assert product.category == category
    assert variant.sku == "FRZ-00001-IND"
    assert Product.objects.filter(store=home, name="Frazada").count() == 1

    detail = get_product(client, user, product.id)
    assert detail.status_code == 200
    assert detail.json()["section"] == {"name": "Kitsune", "slug": "kitsune"}


def test_staff_patch_rejects_another_categorys_name_and_keeps_the_row_unchanged(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    section = make_section(home)
    make_category(home, section, slug="frazada", name="Frazada", sku_code="FRZ")
    category = make_category(home, section, slug="almohada", name="Almohada", sku_code="ALM")

    response = patch_category(
        client, user, category.id, {"name": "  frazada ", "section": "kawaii"}
    )

    assert_problem_details(response, status=400, code="category_name_taken")
    category.refresh_from_db()
    assert category.name == "Almohada"
    assert category.section == section


def test_staff_patch_allows_renaming_a_category_to_its_own_current_name(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    section = make_section(home)
    category = make_category(home, section, slug="frazada", name="Frazada", sku_code="FRZ")

    response = patch_category(client, user, category.id, {"name": "Frazada"})

    assert response.status_code == 200
    category.refresh_from_db()
    assert category.name == "Frazada"


def test_staff_patch_rejects_fields_other_than_name_and_section(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    section = make_section(home)
    category = make_category(home, section)

    for field, value in (
        ("sku_code", "NEW"),
        ("shape", "contour"),
        ("label_format", "keychain_tag"),
        ("attributes", []),
        ("options", []),
        ("slug", "otro"),
    ):
        response = patch_category(client, user, category.id, {field: value})
        assert_problem_details(response, status=400, code="validation_error")


def test_staff_patch_to_an_inactive_section_is_rejected(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    section = make_section(home)
    make_section(home, slug="retired", name="Retired", is_active=False)
    category = make_category(home, section)

    response = patch_category(client, user, category.id, {"section": "retired"})

    assert_problem_details(response, status=400, code="validation_error")
    category.refresh_from_db()
    assert category.section == section


def test_staff_patch_is_owner_only_and_store_scoped(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    home_section = make_section(home)
    home_category = make_category(home, home_section)
    other_section = make_section(anime, slug="anime", name="Anime")
    other_category = make_category(
        anime, other_section, slug="other-frazada", name="Other Frazada", sku_code="OTH"
    )

    response = patch_category(client, user, home_category.id, {"name": "Renamed"})
    assert_problem_details(response, status=403, code="permission_denied")

    grant_membership(user=user, store=home, role_name="owner")
    response = patch_category(client, user, other_category.id, {"name": "Renamed"})
    assert_problem_details(response, status=404, code="not_found")


def test_staff_product_list_filters_by_derived_section_and_never_leaks_another_store(
    client, home, anime, user
):
    grant_membership(user=user, store=home, role_name="content_editor")
    kawaii = make_section(home, slug="kawaii", name="Kawaii")
    kitsune = make_section(home, slug="kitsune", name="Kitsune")
    kawaii_category = make_category(home, kawaii, slug="frazada", name="Frazada")
    kitsune_category = make_category(home, kitsune, slug="figura", name="Figura", sku_code="FIG")
    kawaii_product = make_product(
        home, kawaii_category, name="Kawaii product", slug="kawaii-product"
    )
    make_product(home, kitsune_category, name="Kitsune product", slug="kitsune-product")
    anime_category = make_category(
        anime,
        make_section(anime, slug="kawaii", name="Anime Kawaii"),
        slug="anime-cat",
        name="Anime",
    )
    make_product(anime, anime_category, name="Anime product", slug="anime-product")

    response = get_products(client, user, section="kawaii")

    assert response.status_code == 200
    assert [item["slug"] for item in response.json()["results"]] == ["kawaii-product"]
    assert response.json()["results"][0]["section"] == {"name": "Kawaii", "slug": "kawaii"}
    assert "Anime product" not in response.content.decode()

    detail = get_product(client, user, kawaii_product.id)
    assert detail.json()["section"] == {"name": "Kawaii", "slug": "kawaii"}
