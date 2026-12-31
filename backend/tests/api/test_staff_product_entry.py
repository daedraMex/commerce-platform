from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.services import grant_membership
from apps.catalog.models import Category, Design, Product, ProductVariant, Supplier
from apps.stores.models import Store
from tests.api.helpers import assert_problem_details
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

STAFF_PRODUCTS_URL = "/api/v1/staff/products/"
STAFF_PRODUCT_DETAIL_URL = "/api/v1/staff/products/{id}/"
STAFF_PRODUCT_VARIANTS_URL = "/api/v1/staff/products/{id}/variants/"
STAFF_VARIANT_DEACTIVATE_URL = "/api/v1/staff/products/{id}/variants/{variant_id}/deactivate/"
STAFF_SUPPLIERS_URL = "/api/v1/staff/suppliers/"

SIZE_SCHEMA = [
    {
        "code": "size",
        "label": "Size",
        "values": [
            {"code": "IND", "label": "Individual", "width_cm": 110, "height_cm": 160},
            {"code": "MAT", "label": "Matrimonial", "width_cm": 210, "height_cm": 160},
            {"code": "KING", "label": "King", "width_cm": 220, "height_cm": 180},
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

KEYCHAIN_SCHEMA = [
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
            {"code": "NEZUKO", "label": "Nezuko"},
            {"code": "MIX", "label": "Assorted"},
        ],
    },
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


def bearer(user):
    return f"Bearer {AccessToken.for_user(user)}"


def make_category(store, *, name="Frazada", slug="frazada", sku_code="FRZ", **extra):
    return Category.objects.create(
        store=store,
        section=ensure_section(store),
        name=name,
        slug=slug,
        sku_code=sku_code,
        shape=extra.pop("shape", Category.Shape.RECTANGLE),
        option_schema=extra.pop("option_schema", SIZE_SCHEMA),
        attribute_schema=extra.pop("attribute_schema", MATERIAL_ATTRIBUTE),
        **extra,
    )


def make_existing_product(store, category, *, name="Existing", slug="existing"):
    supplier = Supplier.objects.create(store=store, name="Beka")
    design = Design.objects.create(
        store=store,
        supplier=supplier,
        name=name,
        supplier_design_name=f"{slug}-design",
    )
    product = Product.objects.create(
        store=store,
        category=category,
        design=design,
        name=name,
        slug=slug,
        attributes={"material": "Flannel"},
    )
    variant = ProductVariant.objects.create(
        product=product,
        option_values={"size": "MAT"},
        price=Decimal("499.00"),
        cost=Decimal("200.00"),
    )
    return product, variant


def post_product(client, user, body, *, slug="home"):
    return client.post(
        STAFF_PRODUCTS_URL,
        body,
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=slug,
    )


def patch_product(client, user, product_id, body, *, slug="home"):
    return client.patch(
        STAFF_PRODUCT_DETAIL_URL.format(id=product_id),
        body,
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=slug,
    )


def post_supplier(client, user, body, *, slug="home"):
    return client.post(
        STAFF_SUPPLIERS_URL,
        body,
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=slug,
    )


def test_staff_create_product_with_variants_generates_every_sku(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_category(home)

    response = post_product(
        client,
        user,
        {
            "category": "frazada",
            "name": "Frazada Térmica",
            "description": "Sublimated flannel.",
            "attributes": {"material": "Flannel premier"},
            "variants": [
                {"option_values": {"size": "IND"}, "price": "399.00", "cost": "200.00"},
                {"option_values": {"size": "MAT"}, "price": "499.00"},
            ],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Frazada Térmica"
    assert body["description"] == "Sublimated flannel."
    assert body["attributes"] == [
        {
            "code": "material",
            "label": "Material",
            "type": "text",
            "value": "Flannel premier",
        }
    ]
    assert [variant["sku"] for variant in body["variants"]] == [
        "FRZ-00001-IND",
        "FRZ-00001-MAT",
    ]
    assert all(variant["is_active"] for variant in body["variants"])
    assert all(variant["id"] for variant in body["variants"])

    product = Product.objects.get(pk=body["id"])
    assert product.store == home
    assert product.design.supplier.name == "Por definir"
    assert product.variants.count() == 2


def test_staff_create_product_with_a_chosen_supplier(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_category(home)
    supplier = Supplier.objects.create(store=home, name="Beka")

    response = post_product(
        client,
        user,
        {
            "category": "frazada",
            "name": "Frazada Térmica",
            "attributes": {"material": "Flannel"},
            "supplier": supplier.id,
            "variants": [{"option_values": {"size": "IND"}, "price": "399.00"}],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["supplier"] == {"id": supplier.id, "name": "Beka"}
    product = Product.objects.get(pk=body["id"])
    assert product.design.supplier == supplier
    assert Supplier.objects.filter(store=home, name="Por definir").count() == 0


def test_staff_create_cannot_use_another_stores_supplier(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_category(home)
    other_supplier = Supplier.objects.create(store=anime, name="Beka")

    response = post_product(
        client,
        user,
        {
            "category": "frazada",
            "name": "Frazada Térmica",
            "attributes": {"material": "Flannel"},
            "supplier": other_supplier.id,
            "variants": [{"option_values": {"size": "IND"}, "price": "399.00"}],
        },
    )

    assert response.status_code == 400
    assert Product.objects.count() == 0
    assert Design.objects.count() == 0
    assert Supplier.objects.filter(store=home).count() == 0


def test_staff_create_rejects_an_inactive_supplier(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_category(home)
    supplier = Supplier.objects.create(store=home, name="Beka", is_active=False)

    response = post_product(
        client,
        user,
        {
            "category": "frazada",
            "name": "Frazada Térmica",
            "attributes": {"material": "Flannel"},
            "supplier": supplier.id,
            "variants": [{"option_values": {"size": "IND"}, "price": "399.00"}],
        },
    )

    assert response.status_code == 400
    assert Product.objects.count() == 0


def test_staff_suppliers_lists_only_the_stores_active_suppliers(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    Supplier.objects.create(store=home, name="Beka")
    Supplier.objects.create(store=home, name="El Camen")
    Supplier.objects.create(store=home, name="Retired", is_active=False)
    Supplier.objects.create(store=anime, name="Marvic")

    response = client.get(
        STAFF_SUPPLIERS_URL,
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE="home",
    )

    assert response.status_code == 200
    names = [supplier["name"] for supplier in response.json()]
    assert names == ["Beka", "El Camen"]


def test_staff_suppliers_requires_catalog_manage(client, home, user):
    grant_membership(user=user, store=home, role_name="warehouse")
    Supplier.objects.create(store=home, name="Beka")

    response = client.get(
        STAFF_SUPPLIERS_URL,
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE="home",
    )

    assert_problem_details(response, status=403, code="permission_denied")


def test_staff_create_a_supplier_returns_it_with_201(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")

    response = post_supplier(client, user, {"name": "  Beka   Store  "})

    assert response.status_code == 201
    body = response.json()
    assert body == {"id": body["id"], "name": "Beka Store"}
    supplier = Supplier.objects.get(pk=body["id"])
    assert supplier.store == home
    assert supplier.name == "Beka Store"
    assert supplier.is_active is True


def test_staff_create_a_supplier_reuses_an_active_same_name_ignoring_case_and_spacing(
    client, home, user
):
    grant_membership(user=user, store=home, role_name="content_editor")
    supplier = Supplier.objects.create(store=home, name="Beka  Store")

    response = post_supplier(client, user, {"name": "beka store"})

    assert response.status_code == 200
    assert response.json() == {"id": supplier.id, "name": "Beka  Store"}
    assert Supplier.objects.filter(store=home).count() == 1


def test_staff_create_a_supplier_reactivates_an_inactive_same_name(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    supplier = Supplier.objects.create(store=home, name="Beka", is_active=False)

    response = post_supplier(client, user, {"name": "  beka "})

    assert response.status_code == 200
    assert response.json() == {"id": supplier.id, "name": "Beka"}
    supplier.refresh_from_db()
    assert supplier.is_active is True
    assert Supplier.objects.filter(store=home).count() == 1


def test_staff_create_a_supplier_prefers_the_active_same_name_over_an_inactive_one(
    client, home, user
):
    grant_membership(user=user, store=home, role_name="content_editor")
    inactive = Supplier.objects.create(store=home, name="Beka", is_active=False)
    active = Supplier.objects.create(store=home, name="beka")

    response = post_supplier(client, user, {"name": "  Beka "})

    assert response.status_code == 200
    assert response.json() == {"id": active.id, "name": "beka"}
    inactive.refresh_from_db()
    assert inactive.is_active is False
    assert Supplier.objects.filter(store=home).count() == 2


def test_staff_create_a_supplier_rejects_the_reserved_placeholder_name(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")

    response = post_supplier(client, user, {"name": "  por   definir "})

    assert_problem_details(response, status=400, code="supplier_name_reserved")
    assert Supplier.objects.filter(store=home).count() == 0


def test_staff_create_a_supplier_never_reuses_another_stores_supplier(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    other_supplier = Supplier.objects.create(store=anime, name="Beka")

    response = post_supplier(client, user, {"name": "beka"})

    assert response.status_code == 201
    body = response.json()
    assert body["id"] != other_supplier.id
    assert Supplier.objects.filter(store=home, name="beka").count() == 1
    assert Supplier.objects.filter(store=anime).count() == 1
    assert Supplier.objects.get(pk=other_supplier.id).name == "Beka"


def test_staff_create_a_supplier_requires_catalog_manage(client, home, user):
    grant_membership(user=user, store=home, role_name="warehouse")

    response = post_supplier(client, user, {"name": "Beka"})

    assert_problem_details(response, status=403, code="permission_denied")
    assert Supplier.objects.filter(store=home).count() == 0


def test_staff_add_a_variant_later(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    category = make_category(home)
    product, _ = make_existing_product(home, category)

    response = client.post(
        STAFF_PRODUCT_VARIANTS_URL.format(id=product.id),
        {"option_values": {"size": "KING"}, "price": "599.00", "cost": "250.00"},
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE="home",
    )

    assert response.status_code == 201
    skus = [variant["sku"] for variant in response.json()["variants"]]
    assert "FRZ-00001-KING" in skus
    assert ProductVariant.objects.filter(product=product, sku="FRZ-00001-KING").exists()


def test_staff_edit_a_variant_price(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    category = make_category(home)
    product, variant = make_existing_product(home, category)

    response = patch_product(
        client,
        user,
        product.id,
        {"variants": [{"id": variant.id, "price": "555.00"}]},
    )

    assert response.status_code == 200
    variant.refresh_from_db()
    assert variant.price == Decimal("555.00")
    assert response.json()["variants"][0]["price"] == "555.00"


def test_staff_edit_product_fields_without_changing_the_sku(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    category = make_category(home)
    product, variant = make_existing_product(home, category)
    original_sku = variant.sku

    response = patch_product(
        client,
        user,
        product.id,
        {
            "name": "Frazada Renombrada",
            "description": "A new description.",
            "attributes": {"material": "Cotton"},
        },
    )

    assert response.status_code == 200
    product.refresh_from_db()
    variant.refresh_from_db()
    assert product.name == "Frazada Renombrada"
    assert product.description == "A new description."
    assert product.attributes == {"material": "Cotton"}
    assert product.category_id == category.id
    assert product.store_id == home.id
    assert variant.sku == original_sku


def test_staff_deactivate_a_variant_and_never_delete_it(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    category = make_category(home)
    product, variant = make_existing_product(home, category)

    response = client.post(
        STAFF_VARIANT_DEACTIVATE_URL.format(id=product.id, variant_id=variant.id),
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE="home",
    )

    assert response.status_code == 200
    variant.refresh_from_db()
    assert variant.is_active is False
    assert ProductVariant.objects.filter(pk=variant.pk).exists()
    assert response.json()["variants"] == []


def test_staff_create_an_assorted_pack_and_a_mixed_pack(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_category(
        home,
        name="Llavero Demon Slayer",
        slug="llavero-demon-slayer",
        sku_code="LDS",
        shape=Category.Shape.CONTOUR,
        option_schema=KEYCHAIN_SCHEMA,
        attribute_schema=[],
    )

    response = post_product(
        client,
        user,
        {
            "category": "llavero-demon-slayer",
            "name": "Llavero Tanjiro",
            "attributes": {},
            "variants": [
                {
                    "option_values": {"presentation": "PZA", "character": "TANJIRO"},
                    "price": "25.00",
                    "cost": "10.00",
                },
                {
                    "option_values": {"presentation": "MDC", "character": "TANJIRO"},
                    "price": "120.00",
                    "cost": "60.00",
                },
                {
                    "option_values": {"presentation": "MDC", "character": "MIX"},
                    "price": "120.00",
                    "cost": "60.00",
                },
            ],
        },
    )

    assert response.status_code == 201
    assert [variant["sku"] for variant in response.json()["variants"]] == [
        "LDS-00001-MDC-MIX",
        "LDS-00001-MDC-TANJIRO",
        "LDS-00001-PZA-TANJIRO",
    ]


def test_staff_reject_mix_on_a_piece(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_category(
        home,
        name="Llavero Demon Slayer",
        slug="llavero-demon-slayer",
        sku_code="LDS",
        option_schema=KEYCHAIN_SCHEMA,
        attribute_schema=[],
    )

    response = post_product(
        client,
        user,
        {
            "category": "llavero-demon-slayer",
            "name": "Llavero MIX",
            "attributes": {},
            "variants": [
                {
                    "option_values": {"presentation": "PZA", "character": "MIX"},
                    "price": "25.00",
                }
            ],
        },
    )

    assert response.status_code == 400
    assert Product.objects.count() == 0


def test_staff_create_requires_catalog_manage(client, home, user):
    grant_membership(user=user, store=home, role_name="warehouse")
    make_category(home)

    response = post_product(
        client,
        user,
        {
            "category": "frazada",
            "name": "Frazada Térmica",
            "attributes": {"material": "Flannel"},
            "variants": [{"option_values": {"size": "IND"}, "price": "399.00"}],
        },
    )

    assert_problem_details(response, status=403, code="permission_denied")
    assert Product.objects.count() == 0


def test_staff_edit_requires_catalog_manage(client, home, user):
    grant_membership(user=user, store=home, role_name="warehouse")
    category = make_category(home)
    product, _ = make_existing_product(home, category)

    response = patch_product(client, user, product.id, {"name": "New name"})

    assert_problem_details(response, status=403, code="permission_denied")


def test_staff_create_cannot_use_another_stores_category(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_category(anime)

    response = post_product(
        client,
        user,
        {
            "category": "frazada",
            "name": "Frazada Térmica",
            "attributes": {"material": "Flannel"},
            "variants": [{"option_values": {"size": "IND"}, "price": "399.00"}],
        },
    )

    assert response.status_code == 400
    assert Product.objects.filter(store=home).count() == 0
    assert Product.objects.filter(store=anime).count() == 0


def test_staff_cannot_edit_or_deactivate_another_stores_product(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    category = make_category(anime)
    product, variant = make_existing_product(anime, category)

    patch = patch_product(client, user, product.id, {"name": "Hijacked"})
    assert_problem_details(patch, status=404, code="not_found")

    deactivate = client.post(
        STAFF_VARIANT_DEACTIVATE_URL.format(id=product.id, variant_id=variant.id),
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE="home",
    )
    assert_problem_details(deactivate, status=404, code="not_found")

    product.refresh_from_db()
    variant.refresh_from_db()
    assert product.name == "Existing"
    assert variant.is_active is True


def test_staff_create_rejects_missing_required_attribute(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    make_category(home)

    response = post_product(
        client,
        user,
        {
            "category": "frazada",
            "name": "Frazada Térmica",
            "attributes": {},
            "variants": [{"option_values": {"size": "IND"}, "price": "399.00"}],
        },
    )

    assert response.status_code == 400
    assert Product.objects.count() == 0


def test_staff_edit_with_an_unknown_variant_does_not_rename_the_product(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    category = make_category(home)
    product, _ = make_existing_product(home, category)

    response = patch_product(
        client,
        user,
        product.id,
        {"name": "Renamed", "variants": [{"id": 999999, "price": "1.00"}]},
    )

    assert_problem_details(response, status=400, code="validation_error")
    product.refresh_from_db()
    assert product.name == "Existing"


def test_staff_edit_rolls_back_an_earlier_price_when_a_later_variant_fails(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    category = make_category(home)
    product, first = make_existing_product(home, category)
    second = ProductVariant.objects.create(
        product=product,
        option_values={"size": "KING"},
        price=Decimal("599.00"),
        cost=Decimal("250.00"),
    )

    response = patch_product(
        client,
        user,
        product.id,
        {
            "variants": [
                {"id": first.id, "price": "111.00"},
                {"id": 999999, "price": "1.00"},
            ]
        },
    )

    assert_problem_details(response, status=400, code="validation_error")
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.price == Decimal("499.00")
    assert second.price == Decimal("599.00")


def test_staff_edit_variant_entry_without_an_id_is_rejected(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    category = make_category(home)
    product, variant = make_existing_product(home, category)

    response = patch_product(client, user, product.id, {"variants": [{"price": "5.00"}]})

    assert_problem_details(response, status=400, code="validation_error")
    variant.refresh_from_db()
    assert variant.price == Decimal("499.00")
