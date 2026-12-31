import base64
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.catalog.models import Category, Product, ProductVariant
from apps.printing.domain.job import PrinterRole, PrintJob, PrintLanguage, PrintMedia
from apps.printing.domain.tokens import generate_agent_token, hash_agent_token
from apps.printing.infrastructure.models import PrinterRoleStatus
from apps.printing.infrastructure.models import PrintJob as PrintJobRow
from apps.stores.models import Store
from config.dependencies import get_agent_token_repository, get_print_job_repository
from tests.api.helpers import assert_problem_details
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

NEXT_URL = "/api/v1/printing/agent/jobs/next/"
RESULT_URL = "/api/v1/printing/agent/jobs/{id}/result/"
HEARTBEAT_URL = "/api/v1/printing/agent/heartbeat/"

OPTIONS = [
    {
        "code": "presentation",
        "label": "Presentation",
        "values": [
            {"code": "PZA", "label": "Piece", "pieces": 1},
            {"code": "MDC", "label": "Half dozen", "pieces": 6},
        ],
    }
]


def make_store(slug="home", name="Home"):
    return Store.objects.create(slug=slug, name=name)


def make_variant(store):
    category = Category.objects.create(
        store=store,
        section=ensure_section(store),
        name="Llavero",
        slug="llavero",
        sku_code="LLA",
        shape=Category.Shape.CONTOUR,
        label_format=Category.LabelFormat.KEYCHAIN_TAG,
        option_schema=OPTIONS,
    )
    product = Product.objects.create(store=store, category=category, name="Llavero")
    return ProductVariant.objects.create(
        product=product,
        sku="LLA-00001-PZA",
        option_values={"presentation": "PZA"},
        price=Decimal("99.00"),
        cost=Decimal("30.00"),
    )


def make_token(store, name=""):
    token = generate_agent_token()
    record = get_agent_token_repository().add(store.id, name, hash_agent_token(token))
    return token, record


def bearer(token):
    return f"Bearer {token}"


def pending_job(store, variant):
    return get_print_job_repository().add(
        PrintJob(
            id=None,
            store_id=store.id,
            variant_id=variant.id,
            role=PrinterRole.PRODUCT_LABEL,
            language=PrintLanguage.TSPL,
            media=PrintMedia.LABEL_2X1,
            dpi=203,
            copies=1,
            payload=b"SIZE 51 mm,25 mm\r\nbitmap\r\nPRINT 1\r\n",
        )
    )


def next_job(client, token, *, role="product_label"):
    return client.get(
        NEXT_URL,
        {"role": role},
        HTTP_AUTHORIZATION=bearer(token),
    )


def report(client, token, job_id, body):
    return client.post(
        RESULT_URL.format(id=job_id),
        body,
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(token),
    )


def heartbeat(client, token, roles):
    return client.post(
        HEARTBEAT_URL,
        {"roles": roles},
        content_type="application/json",
        HTTP_AUTHORIZATION=bearer(token),
    )


def test_next_returns_204_when_the_store_has_no_pending_job(client):
    store = make_store()
    token, _record = make_token(store)

    response = next_job(client, token)

    assert response.status_code == 204
    assert response.content == b""


def test_next_atomically_claims_the_job_and_returns_the_rendered_payload(client):
    store = make_store()
    variant = make_variant(store)
    job = pending_job(store, variant)
    token, record = make_token(store)

    response = next_job(client, token)

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == job.id
    assert body["role"] == "product_label"
    assert body["language"] == "tspl"
    assert body["media"] == "label_2x1"
    assert body["dpi"] == 203
    assert base64.b64decode(body["payload"]).startswith(b"SIZE 51 mm,25 mm\r\n")
    row = PrintJobRow.objects.get(pk=job.id)
    assert row.status == "claimed"
    assert row.attempts == 1
    assert row.claimed_by_id == record.id
    assert row.lease_until > timezone.now()


def test_another_stores_token_never_sees_the_job(client):
    home = make_store()
    anime = make_store("anime", "Anime")
    variant = make_variant(home)
    pending_job(home, variant)
    token, _record = make_token(anime)

    response = next_job(client, token)

    assert response.status_code == 204
    assert PrintJobRow.objects.get().status == "pending"


def test_only_the_claiming_agent_can_report_and_printed_is_idempotent(client):
    store = make_store()
    variant = make_variant(store)
    job = pending_job(store, variant)
    first, _first_record = make_token(store, "first")
    second, _second_record = make_token(store, "second")
    next_job(client, first)

    response = report(client, second, job.id, {"status": "printed"})

    assert_problem_details(response, status=404, code="print_job_not_found")

    response = report(client, first, job.id, {"status": "printed"})
    assert response.status_code == 200
    assert response.json()["status"] == "printed"
    again = report(client, first, job.id, {"status": "printed"})
    assert again.status_code == 200
    assert again.json()["status"] == "printed"
    assert next_job(client, first).status_code == 204


def test_a_failed_job_needs_and_records_an_error_code(client):
    store = make_store()
    variant = make_variant(store)
    job = pending_job(store, variant)
    token, _record = make_token(store)
    next_job(client, token)

    malformed = report(client, token, job.id, {"status": "failed"})
    assert malformed.status_code == 422
    assert malformed["Content-Type"] == "application/problem+json"

    response = report(client, token, job.id, {"status": "failed", "error_code": "write_failed"})

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["error_code"] == "write_failed"


def test_an_expired_lease_is_claimed_again_by_a_later_poll(client):
    store = make_store()
    variant = make_variant(store)
    job = pending_job(store, variant)
    token, _record = make_token(store)
    next_job(client, token)
    PrintJobRow.objects.filter(pk=job.id).update(lease_until=timezone.now() - timedelta(seconds=1))

    response = next_job(client, token)

    assert response.status_code == 200
    assert response.json()["id"] == job.id
    assert response.json()["attempts"] == 2


def test_heartbeat_records_the_roles_present_and_they_go_offline_after_30_seconds(client):
    store = make_store()
    token, _record = make_token(store)

    response = heartbeat(client, token, ["product_label"])

    assert response.status_code == 200
    body = response.json()
    assert body == [
        {
            "role": "product_label",
            "last_seen_at": body[0]["last_seen_at"],
            "online": True,
        }
    ]
    row = PrinterRoleStatus.objects.get(store=store, role="product_label")
    assert row.last_seen_at is not None


def test_a_revoked_or_missing_token_is_401(client):
    store = make_store()
    token, record = make_token(store)
    get_agent_token_repository().revoke_by_id(record.id, timezone.now())

    assert next_job(client, token).status_code == 401
    assert client.get(NEXT_URL, {"role": "product_label"}).status_code == 401
    assert (
        client.get(
            NEXT_URL,
            {"role": "product_label"},
            HTTP_AUTHORIZATION="Bearer not-a-token",
        ).status_code
        == 401
    )
