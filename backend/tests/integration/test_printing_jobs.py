from datetime import timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.catalog.models import Category, Product, ProductVariant
from apps.printing.domain.job import (
    PrinterRole,
    PrintJob,
    PrintJobStatus,
    PrintLanguage,
    PrintMedia,
)
from apps.printing.domain.tokens import (
    generate_agent_token,
    hash_agent_token,
)
from apps.printing.infrastructure.models import PrintAgentToken
from apps.printing.infrastructure.models import PrintJob as PrintJobRow
from apps.stores.models import Store
from config.dependencies import get_agent_token_repository, get_print_job_repository
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

OPTIONS = [
    {
        "code": "presentation",
        "label": "Presentation",
        "values": [
            {"code": "PZA", "label": "Piece", "pieces": 1},
            {"code": "MDC", "label": "Half dozen", "pieces": 6},
        ],
    },
]


def make_store(slug="home", name="Home"):
    return Store.objects.create(slug=slug, name=name)


def make_variant(store, *, sku="LLA-00001-PZA", option_values=None):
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
        sku=sku,
        option_values=option_values or {"presentation": "PZA"},
        price=Decimal("99.00"),
        cost=Decimal("30.00"),
    )


def make_token(store, name=""):
    return get_agent_token_repository().add(
        store.id, name, hash_agent_token(generate_agent_token())
    )


def pending_job(store, variant, *, payload=b"payload", copies=1):
    return get_print_job_repository().add(
        PrintJob(
            id=None,
            store_id=store.id,
            variant_id=variant.id if variant is not None else None,
            role=PrinterRole.PRODUCT_LABEL,
            language=PrintLanguage.TSPL,
            media=PrintMedia.LABEL_2X1,
            dpi=203,
            copies=copies,
            payload=payload,
        )
    )


def test_create_print_agent_token_shows_the_token_once_and_stores_only_its_hash():
    store = make_store()
    out = StringIO()

    call_command("create_print_agent_token", "--store", "home", stdout=out)

    token = out.getvalue().strip()
    row = PrintAgentToken.objects.get(store=store)
    assert token
    assert row.token_hash == hash_agent_token(token)
    assert row.token_hash != token
    assert not PrintAgentToken.objects.filter(token_hash=token).exists()


def test_revoke_print_agent_token_by_value_and_by_store():
    store = make_store()
    first = StringIO()
    second = StringIO()
    call_command("create_print_agent_token", "--store", "home", stdout=first)
    call_command("create_print_agent_token", "--store", "home", stdout=second)
    repository = get_agent_token_repository()

    call_command("revoke_print_agent_token", "--token", first.getvalue().strip())
    assert repository.active_by_hash(hash_agent_token(first.getvalue().strip())) is None
    assert repository.active_by_hash(hash_agent_token(second.getvalue().strip())) is not None

    call_command("revoke_print_agent_token", "--store", "home")
    assert repository.active_by_hash(hash_agent_token(second.getvalue().strip())) is None
    assert PrintAgentToken.objects.filter(store=store, revoked_at__isnull=True).count() == 0


def test_claiming_is_atomic_per_store_and_role_and_uses_a_60_second_lease():
    store = make_store()
    variant = make_variant(store)
    job = pending_job(store, variant)
    repository = get_print_job_repository()
    first = make_token(store)
    second = make_token(store)
    now = timezone.now()

    claimed = repository.claim_next(
        store.id, PrinterRole.PRODUCT_LABEL, first.id, now, now + timedelta(seconds=60)
    )

    assert claimed.id == job.id
    assert claimed.status is PrintJobStatus.CLAIMED
    assert claimed.attempts == 1
    assert claimed.lease_until == now + timedelta(seconds=60)
    assert repository.claim_next(store.id, PrinterRole.PRODUCT_LABEL, second.id, now, now) is None


def test_an_expired_lease_returns_a_claimed_job_to_the_queue():
    store = make_store()
    variant = make_variant(store)
    job = pending_job(store, variant)
    repository = get_print_job_repository()
    first = make_token(store)
    second = make_token(store)
    now = timezone.now()
    repository.claim_next(
        store.id, PrinterRole.PRODUCT_LABEL, first.id, now, now + timedelta(seconds=60)
    )

    later = now + timedelta(seconds=61)
    claimed = repository.claim_next(
        store.id, PrinterRole.PRODUCT_LABEL, second.id, later, later + timedelta(seconds=60)
    )

    assert claimed.id == job.id
    assert claimed.status is PrintJobStatus.CLAIMED
    assert claimed.attempts == 2
    assert claimed.claimed_by_id == second.id


def test_only_the_claiming_agent_can_report_and_a_repeat_is_a_no_op():
    store = make_store()
    variant = make_variant(store)
    job = pending_job(store, variant)
    repository = get_print_job_repository()
    first = make_token(store)
    second = make_token(store)
    now = timezone.now()
    repository.claim_next(
        store.id, PrinterRole.PRODUCT_LABEL, first.id, now, now + timedelta(seconds=60)
    )

    assert repository.report_result(store.id, job.id, second.id, "printed", "", now) is None

    printed = repository.report_result(store.id, job.id, first.id, "printed", "", now)
    assert printed.status is PrintJobStatus.PRINTED
    again = repository.report_result(store.id, job.id, first.id, "printed", "", now)
    assert again.status is PrintJobStatus.PRINTED
    assert repository.claim_next(store.id, PrinterRole.PRODUCT_LABEL, first.id, now, now) is None


def test_the_retention_task_blanks_old_finished_payloads_and_keeps_the_status_row():
    store = make_store()
    variant = make_variant(store)
    old_printed = pending_job(store, variant, payload=b"old-printed")
    old_failed = pending_job(store, variant, payload=b"old-failed")
    old_pending = pending_job(store, variant, payload=b"old-pending")
    old_claimed = pending_job(store, variant, payload=b"old-claimed")
    recent_printed = pending_job(store, variant, payload=b"recent-printed")
    old = timezone.now() - timedelta(days=31)
    PrintJobRow.objects.filter(pk=old_printed.id).update(
        created_at=old, status=PrintJobStatus.PRINTED.value
    )
    PrintJobRow.objects.filter(pk=old_failed.id).update(
        created_at=old, status=PrintJobStatus.FAILED.value
    )
    PrintJobRow.objects.filter(pk=old_pending.id).update(created_at=old)
    PrintJobRow.objects.filter(pk=old_claimed.id).update(
        created_at=old, status=PrintJobStatus.CLAIMED.value
    )
    PrintJobRow.objects.filter(pk=recent_printed.id).update(status=PrintJobStatus.PRINTED.value)

    pruned = get_print_job_repository().prune_payloads(timezone.now() - timedelta(days=30))

    old_printed_row = PrintJobRow.objects.get(pk=old_printed.id)
    old_failed_row = PrintJobRow.objects.get(pk=old_failed.id)
    assert pruned == 2
    assert old_printed_row.payload == b""
    assert old_printed_row.payload_pruned_at is not None
    assert old_printed_row.status == PrintJobStatus.PRINTED.value
    assert old_failed_row.payload == b""
    assert PrintJobRow.objects.get(pk=old_pending.id).payload == b"old-pending"
    assert PrintJobRow.objects.get(pk=old_claimed.id).payload == b"old-claimed"
    assert PrintJobRow.objects.get(pk=recent_printed.id).payload == b"recent-printed"


def test_a_heartbeat_records_only_the_roles_present_and_they_go_offline_after_30_seconds():
    store = make_store()
    repository = get_print_job_repository()
    now = timezone.now()

    statuses = repository.record_heartbeat(store.id, [PrinterRole.PRODUCT_LABEL], now)

    assert len(statuses) == 1
    assert statuses[0].role is PrinterRole.PRODUCT_LABEL
    assert statuses[0].is_online(now)
    assert not statuses[0].is_online(now + timedelta(seconds=31))
    assert [status.role for status in repository.role_statuses(store.id)] == [
        PrinterRole.PRODUCT_LABEL
    ]
