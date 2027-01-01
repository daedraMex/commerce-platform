from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.services import grant_membership
from apps.catalog.models import Category, Product, ProductVariant
from apps.stores.models import Store
from tests.api.helpers import assert_problem_details
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

STAFF_CATEGORIES_URL = "/api/v1/staff/categories/"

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

SIZE_OPTIONS = [
    {
        "code": "size",
        "label": "Size",
        "values": [
            {"code": "IND", "label": "Individual", "width_cm": 110, "height_cm": 160},
            {"code": "MAT", "label": "Matrimonial", "width_cm": 210, "height_cm": 160},
        ],
    }
]

MATERIAL_ATTRIBUTE = [
    {
        "code": "material",
        "label": "Material",
        "type": "text",
        "choices": [],
        "required": True,
    }
]


@pytest.fixture
def home():
    store = Store.objects.create(slug="home", name="Home")
    ensure_section(store)
    return store


@pytest.fixture
def anime():
    store = Store.objects.create(slug="anime", name="Anime")
    ensure_section(store)
    return store


@pytest.fixture
def user():
    return get_user_model().objects.create_user(email="ana@example.com", password="s3cret-pass")


def bearer(user):
    return f"Bearer {AccessToken.for_user(user)}"


def post_category(client, user, body, *, store="home"):
    return client.post(
        STAFF_CATEGORIES_URL,
        body,
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=store,
    )


def patch_category(client, user, category_id, body, *, store="home"):
    return client.patch(
        f"{STAFF_CATEGORIES_URL}{category_id}/",
        body,
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=store,
    )


def presentation_options(doc_pieces=12):
    return [
        {
            "code": "presentation",
            "label": "Presentation",
            "values": [
                {"code": "PZA", "label": "Piece", "pieces": 1},
                {"code": "MDC", "label": "Half dozen", "pieces": 6},
                {"code": "DOC", "label": "Dozen", "pieces": doc_pieces},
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


def category_body(**overrides):
    body = {
        "name": "Llavero Demon Slayer",
        "section": "general",
        "sku_code": "LDS",
        "shape": "contour",
        "label_format": "keychain_tag",
        "options": KEYCHAIN_OPTIONS,
        "attributes": MATERIAL_ATTRIBUTE,
    }
    body.update(overrides)
    return body


def make_category(store, *, name="Frazada", slug="frazada", sku_code="FRZ", **extra):
    return Category.objects.create(
        store=store,
        section=ensure_section(store),
        name=name,
        slug=slug,
        sku_code=sku_code,
        shape=extra.pop("shape", Category.Shape.RECTANGLE),
        option_schema=extra.pop("option_schema", SIZE_OPTIONS),
        attribute_schema=extra.pop("attribute_schema", MATERIAL_ATTRIBUTE),
        **extra,
    )


def test_owner_creates_a_valid_category(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")

    response = post_category(
        client,
        user,
        category_body(
            name="Frazada Térmica",
            sku_code="FRZ",
            shape="rectangle",
            label_format="standard_2x1",
            options=SIZE_OPTIONS,
        ),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Frazada Térmica"
    assert body["slug"] == "frazada-termica"
    assert body["sku_code"] == "FRZ"
    assert body["shape"] == "rectangle"
    assert body["options"] == [
        {
            "code": "size",
            "label": "Size",
            "values": [
                {
                    "code": "IND",
                    "label": "Individual",
                    "pieces": None,
                    "width_cm": 110.0,
                    "height_cm": 160.0,
                },
                {
                    "code": "MAT",
                    "label": "Matrimonial",
                    "pieces": None,
                    "width_cm": 210.0,
                    "height_cm": 160.0,
                },
            ],
        }
    ]
    assert body["attributes"] == MATERIAL_ATTRIBUTE

    category = Category.objects.get(slug="frazada-termica")
    assert category.store == home
    assert category.sku_code == "FRZ"
    assert category.label_format == Category.LabelFormat.STANDARD_2X1


def test_valid_category_with_presentation_pieces_and_mix_is_created(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")

    response = post_category(client, user, category_body())

    assert response.status_code == 201
    body = response.json()
    assert body["slug"] == "llavero-demon-slayer"
    assert body["options"][0]["values"][0] == {
        "code": "PZA",
        "label": "Piece",
        "pieces": 1,
        "width_cm": None,
        "height_cm": None,
    }


@pytest.mark.parametrize("role_name", ["store_admin", "content_editor"])
def test_only_owner_can_create_categories(client, home, user, role_name):
    grant_membership(user=user, store=home, role_name=role_name)

    response = post_category(client, user, category_body())

    assert_problem_details(response, status=403, code="permission_denied")
    assert not Category.objects.filter(store=home).exists()


def test_categories_can_still_be_listed_with_catalog_manage(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_category(home)

    response = client.get(
        STAFF_CATEGORIES_URL,
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE="home",
    )

    assert response.status_code == 200
    assert [item["slug"] for item in response.json()] == ["frazada"]


def test_create_requires_authentication(client, home):
    response = client.post(
        STAFF_CATEGORIES_URL,
        category_body(),
        content_type="application/json",
        HTTP_X_STORE="home",
    )

    assert_problem_details(response, status=401, code="not_authenticated")


def test_create_requires_the_store_header(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")

    response = client.post(
        STAFF_CATEGORIES_URL,
        category_body(),
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
    )

    assert_problem_details(response, status=400, code="store_header_missing")


@pytest.mark.parametrize("sku_code", ["FR", "FRZZ", "frz", "F1Z", "F-Z", "fRZ"])
def test_sku_code_must_be_exactly_three_uppercase_letters(client, home, user, sku_code):
    grant_membership(user=user, store=home, role_name="owner")

    response = post_category(client, user, category_body(sku_code=sku_code))

    assert_problem_details(response, status=400, code="validation_error")
    assert not Category.objects.filter(store=home).exists()


def test_duplicate_sku_code_in_the_same_store_is_rejected(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    make_category(home, sku_code="LDS")

    response = post_category(client, user, category_body(sku_code="LDS"))

    assert_problem_details(response, status=400, code="category_sku_code_taken")


def test_duplicate_sku_code_is_ignored_across_stores(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="owner")
    make_category(anime, name="Anime keychain", slug="anime-keychain", sku_code="LDS")

    response = post_category(client, user, category_body(sku_code="LDS"))

    assert response.status_code == 201
    assert Category.objects.get(store=home).sku_code == "LDS"


def test_duplicate_sku_code_of_an_inactive_category_is_rejected(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    make_category(home, sku_code="LDS", is_active=False)

    response = post_category(client, user, category_body(sku_code="LDS"))

    assert_problem_details(response, status=400, code="category_sku_code_taken")


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "Frazada", "sku_code": "NEW"},
        {"name": "Frazada!", "sku_code": "NWX"},
    ],
)
def test_duplicate_name_or_slug_is_rejected(client, home, user, overrides):
    grant_membership(user=user, store=home, role_name="owner")
    make_category(home, name="Frazada", slug="frazada", sku_code="FRZ")

    response = post_category(client, user, category_body(**overrides))

    assert_problem_details(response, status=400, code="category_name_taken")


def test_duplicate_name_in_another_store_is_allowed(client, home, anime, user):
    grant_membership(user=user, store=anime, role_name="owner")
    make_category(home, name="Llavero Demon Slayer", slug="llavero-demon-slayer", sku_code="FRZ")

    response = post_category(client, user, category_body(), store="anime")

    assert response.status_code == 201
    assert Category.objects.get(store=anime).slug == "llavero-demon-slayer"


def test_create_is_scoped_to_the_request_store(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="owner")
    make_category(home, name="Frazada", slug="frazada", sku_code="FRZ")
    grant_membership(user=user, store=anime, role_name="owner")

    response = post_category(client, user, category_body(), store="anime")

    assert response.status_code == 201
    assert Category.objects.filter(store=anime, slug="llavero-demon-slayer").exists()
    assert not Category.objects.filter(store=home, slug="llavero-demon-slayer").exists()


def test_invalid_option_schema_is_rejected(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    invalid = [
        {
            "code": "presentation",
            "label": "Presentation",
            "values": [{"code": "PZA", "label": "Piece", "pieces": 2}],
        }
    ]

    response = post_category(client, user, category_body(options=invalid))

    assert_problem_details(response, status=400, code="validation_error")
    assert not Category.objects.filter(store=home).exists()


def test_invalid_attribute_schema_is_rejected(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    invalid = [{"code": "material", "label": "Material", "type": "colour"}]

    response = post_category(client, user, category_body(attributes=invalid))

    assert_problem_details(response, status=400, code="validation_error")
    assert not Category.objects.filter(store=home).exists()


def test_patch_changing_pieces_of_a_used_presentation_value_is_rejected(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    category = make_category(
        home,
        name="Llavero Demon Slayer",
        slug="llavero-demon-slayer",
        sku_code="LDS",
        option_schema=presentation_options(),
        shape=Category.Shape.CONTOUR,
    )
    product = Product.objects.create(
        store=home,
        category=category,
        attributes={"material": "Metal"},
    )
    variant = ProductVariant.objects.create(
        product=product,
        option_values={"presentation": "DOC", "character": "TANJIRO"},
        sku="LDS-00001-DOC-TANJIRO",
        price=Decimal("150.00"),
        cost=Decimal("50.00"),
    )

    response = patch_category(
        client,
        user,
        category.id,
        {"options": presentation_options(doc_pieces=6)},
    )

    body = assert_problem_details(response, status=400, code="validation_error")
    details = " ".join(error["detail"] for error in body["errors"])
    assert "DOC" in details
    assert "12" in details
    assert "6" in details
    assert variant.sku in details
    assert "Add a new value instead" in details
    category.refresh_from_db()
    assert category.option_schema == presentation_options()


def test_patch_changes_an_unused_presentation_value_and_adds_a_new_one(client, home, user):
    grant_membership(user=user, store=home, role_name="owner")
    category = make_category(
        home,
        name="Llavero Demon Slayer",
        slug="llavero-demon-slayer",
        sku_code="LDS",
        option_schema=presentation_options(),
        shape=Category.Shape.CONTOUR,
    )
    product = Product.objects.create(
        store=home,
        category=category,
        attributes={"material": "Metal"},
    )
    ProductVariant.objects.create(
        product=product,
        option_values={"presentation": "PZA", "character": "TANJIRO"},
        sku="LDS-00001-PZA-TANJIRO",
        price=Decimal("30.00"),
        cost=Decimal("10.00"),
    )
    new_options = presentation_options(doc_pieces=6)
    new_options[0]["values"].append({"code": "MED", "label": "Medium pack", "pieces": 6})

    response = patch_category(client, user, category.id, {"options": new_options})

    assert response.status_code == 200
    category.refresh_from_db()
    assert category.option_schema == new_options
