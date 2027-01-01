from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.services import grant_membership
from apps.catalog.models import Category, Product, ProductVariant
from apps.printing.infrastructure.models import PrintJob
from apps.printing.infrastructure.renderer import decode_qr
from apps.stores.models import Store
from tests.api.helpers import assert_problem_details
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

JOBS_URL = "/api/v1/printing/jobs/"
DETAIL_URL = "/api/v1/printing/jobs/{id}/"
AGENT_PREFIX = "/api/v1/printing/agent/"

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

STANDARD_OPTIONS = [
    {
        "code": "size",
        "label": "Size",
        "values": [{"code": "IND", "label": "Individual", "width_cm": 100, "height_cm": 120}],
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


def bearer(user):
    return f"Bearer {AccessToken.for_user(user)}"


def make_variant(
    store,
    *,
    category_name="Llavero",
    slug="llavero",
    sku_code="LLA",
    label_format=Category.LabelFormat.KEYCHAIN_TAG,
    options=KEYCHAIN_OPTIONS,
    sku="LLA-00001-PZA-TANJIRO",
    option_values=None,
):
    category = Category.objects.create(
        store=store,
        section=ensure_section(store),
        name=category_name,
        slug=slug,
        sku_code=sku_code,
        shape=Category.Shape.CONTOUR,
        label_format=label_format,
        option_schema=options,
    )
    product = Product.objects.create(store=store, category=category, name="Llavero Tanjiro")
    return ProductVariant.objects.create(
        product=product,
        sku=sku,
        option_values=option_values or {"presentation": "PZA", "character": "TANJIRO"},
        price=Decimal("99.00"),
        cost=Decimal("30.00"),
    )


def post_job(client, user, body, *, slug="home"):
    return client.post(
        JOBS_URL,
        body,
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=slug,
    )


def get_job(client, user, job_id, *, slug="home"):
    return client.get(
        DETAIL_URL.format(id=job_id),
        HTTP_AUTHORIZATION=bearer(user),
        HTTP_X_STORE=slug,
    )


def test_staff_creates_a_keychain_piece_job_with_the_short_link_and_status(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    variant = make_variant(home)

    response = post_job(client, user, {"variant": variant.id, "copies": 2})

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert body["role"] == "product_label"
    assert body["language"] == "tspl"
    assert body["media"] == "keychain_tag_63x22"
    assert body["dpi"] == 203
    assert body["copies"] == 2
    assert body["variant"] == variant.id

    variant.refresh_from_db()
    assert variant.label_code
    job = PrintJob.objects.get(pk=body["id"])
    assert job.store == home
    assert job.payload.startswith(b"SIZE 63 mm,22 mm\r\n")
    assert decode_qr(job.payload) == f"HTTPS://Q.BERLEKGROUP.COM/C/{variant.label_code}"

    detail = get_job(client, user, body["id"])
    assert detail.status_code == 200
    assert detail.json()["status"] == "pending"


def test_a_pack_uses_the_2x1_label_and_does_not_get_a_label_code(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    variant = make_variant(
        home,
        sku="LLA-00001-MDC-MIX",
        option_values={"presentation": "MDC", "character": "MIX"},
    )

    response = post_job(client, user, {"variant": variant.id, "copies": 1})

    assert response.status_code == 201
    assert response.json()["media"] == "label_2x1"
    variant.refresh_from_db()
    assert variant.label_code == ""
    assert PrintJob.objects.get(pk=response.json()["id"]).payload.startswith(
        b"SIZE 51 mm,25 mm\r\n"
    )


def test_a_standard_piece_uses_the_2x1_label(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    variant = make_variant(
        home,
        category_name="Frazada",
        slug="frazada",
        sku_code="FRZ",
        label_format=Category.LabelFormat.STANDARD_2X1,
        options=STANDARD_OPTIONS,
        sku="FRZ-00001-IND",
        option_values={"size": "IND"},
    )

    response = post_job(client, user, {"variant": variant.id, "copies": 1})

    assert response.status_code == 201
    assert response.json()["media"] == "label_2x1"


def test_another_stores_variant_is_404_and_creates_no_job(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    variant = make_variant(anime)

    response = post_job(client, user, {"variant": variant.id, "copies": 1})

    assert_problem_details(response, status=404, code="not_found")
    assert PrintJob.objects.count() == 0


def test_a_user_without_catalog_manage_is_403(client, home, user):
    variant = make_variant(home)

    response = post_job(client, user, {"variant": variant.id, "copies": 1})

    assert_problem_details(response, status=403, code="permission_denied")
    assert PrintJob.objects.count() == 0


def test_reading_another_stores_job_is_404(client, home, anime, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    grant_membership(user=user, store=anime, role_name="content_editor")
    variant = make_variant(home)
    created = post_job(client, user, {"variant": variant.id, "copies": 1})
    job_id = created.json()["id"]

    response = get_job(client, user, job_id, slug="anime")

    assert_problem_details(response, status=404, code="print_job_not_found")


def test_copies_must_be_positive(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    variant = make_variant(home)

    response = post_job(client, user, {"variant": variant.id, "copies": 0})

    assert_problem_details(response, status=400, code="validation_error")
    assert PrintJob.objects.count() == 0


def test_copies_above_the_smallint_limit_are_rejected_not_a_server_error(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    variant = make_variant(home)

    response = post_job(client, user, {"variant": variant.id, "copies": 40000})

    assert_problem_details(response, status=400, code="validation_error")
    assert PrintJob.objects.count() == 0


def test_the_store_header_is_required(client, home, user):
    grant_membership(user=user, store=home, role_name="content_editor")
    variant = make_variant(home)

    response = client.post(
        JOBS_URL,
        {"variant": variant.id, "copies": 1},
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(user),
    )

    assert_problem_details(response, status=400, code="store_header_missing")


def test_the_staff_api_is_public_but_the_agent_api_is_not_in_the_schema(client, home, user):
    response = client.get("/api/v1/schema/", HTTP_ACCEPT="application/json")

    paths = response.json()["paths"]
    assert "/api/v1/printing/jobs/" in paths
    assert "/api/v1/printing/jobs/{id}/" in paths
    assert not any(path.startswith(AGENT_PREFIX) for path in paths)
    assert not any("printing/agent" in path for path in paths)
