from dataclasses import replace

import pytest

from apps.catalog.services import VariantRecord
from apps.printing.application.create_label_job import CreateLabelJob, CreateLabelJobCommand
from apps.printing.domain.errors import InvalidPrintJob
from apps.printing.domain.job import PrintMedia
from apps.shared.domain.exceptions import NotFoundError, PermissionDeniedError
from apps.shared.domain.store import StoreReference

HOME = StoreReference(id=1, slug="home", name="Home")
ANIME = StoreReference(id=2, slug="anime", name="Anime")

KEYCHAIN_SCHEMA = (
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
)


class FakeAuthorizer:
    def __init__(self, *, allowed=True):
        self.allowed = allowed
        self.calls = []

    def require(self, user_id, store, permission):
        self.calls.append((user_id, store, permission))
        if not self.allowed:
            raise PermissionDeniedError("You cannot manage the catalog.")


class FakeCatalog:
    def __init__(self, variant):
        self.variant = variant
        self.ensured = []

    def get_variant(self, store, variant_id):
        if store.id != self.variant.store_id or variant_id != self.variant.id:
            return None
        return self.variant

    def ensure_label_code(self, store, *, variant_id):
        self.ensured.append(variant_id)
        return "ACDE"


class FakeRenderer:
    def __init__(self):
        self.calls = []

    def render(self, content, media, copies=1):
        self.calls.append((content, media, copies))
        return b"rendered"


class FakeRepository:
    def __init__(self):
        self.jobs = []

    def add(self, job):
        saved = replace(job, id=len(self.jobs) + 1)
        self.jobs.append(saved)
        return saved


def keychain_variant(**changes):
    variant = VariantRecord(
        id=20,
        store_id=HOME.id,
        product_id=10,
        sku="LLA-00001-PZA-TANJIRO",
        option_values={"presentation": "PZA", "character": "TANJIRO"},
        category_label_format="keychain_tag",
        option_schema=KEYCHAIN_SCHEMA,
        product_name="Llavero Tanjiro",
    )
    return replace(variant, **changes)


def use_case(variant=None, *, allowed=True):
    variant = variant or keychain_variant()
    authorizer = FakeAuthorizer(allowed=allowed)
    catalog = FakeCatalog(variant)
    renderer = FakeRenderer()
    repository = FakeRepository()
    service = CreateLabelJob(
        repository=repository,
        catalog=catalog,
        renderer=renderer,
        authorizer=authorizer,
    )
    return service, authorizer, catalog, renderer, repository


def test_a_keychain_piece_generates_its_code_before_rendering_the_short_link():
    service, authorizer, catalog, renderer, repository = use_case()

    job = service(CreateLabelJobCommand(store=HOME, user_id=7, variant_id=20, copies=3))

    assert authorizer.calls[0][0:3] == (7, HOME, "catalog.manage")
    assert catalog.ensured == [20]
    content, media, copies = renderer.calls[0]
    assert media is PrintMedia.KEYCHAIN_TAG_63X22
    assert copies == 3
    assert content.link == "https://q.berlekgroup.com/c/ACDE"
    assert content.option_text == "Piece · Tanjiro"
    assert content.product_name == "Llavero Tanjiro"
    assert job.id == 1
    assert job.payload == b"rendered"
    assert job.store_id == HOME.id
    assert job.variant_id == 20
    assert job.copies == 3
    assert job.role == "product_label"
    assert job.media is PrintMedia.KEYCHAIN_TAG_63X22
    assert repository.jobs == [job]


def test_a_pack_uses_the_2x1_label_with_the_normal_link_and_no_code():
    variant = keychain_variant(option_values={"presentation": "MDC", "character": "MIX"})
    service, _authorizer, catalog, renderer, _repository = use_case(variant)

    service(CreateLabelJobCommand(store=HOME, user_id=7, variant_id=20, copies=1))

    assert catalog.ensured == []
    content, media, _copies = renderer.calls[0]
    assert media is PrintMedia.LABEL_2X1
    assert content.link == "https://q.berlekgroup.com/home/LLA-00001-PZA-TANJIRO"


def test_a_standard_piece_uses_the_2x1_label():
    variant = keychain_variant(
        category_label_format="standard_2x1",
        option_schema=(),
        option_values={},
        sku="FRZ-00001",
    )
    service, _authorizer, catalog, renderer, _repository = use_case(variant)

    service(CreateLabelJobCommand(store=HOME, user_id=7, variant_id=20, copies=1))

    assert catalog.ensured == []
    assert renderer.calls[0][1] is PrintMedia.LABEL_2X1


def test_another_stores_variant_is_not_found_before_rendering():
    service, _authorizer, _catalog, renderer, _repository = use_case()

    with pytest.raises(NotFoundError):
        service(CreateLabelJobCommand(store=ANIME, user_id=7, variant_id=20, copies=1))

    assert renderer.calls == []


def test_authorization_runs_before_any_catalog_read():
    service, _authorizer, catalog, renderer, _repository = use_case(allowed=False)

    with pytest.raises(PermissionDeniedError):
        service(CreateLabelJobCommand(store=HOME, user_id=7, variant_id=20, copies=1))

    assert catalog.ensured == []
    assert renderer.calls == []


def test_copies_must_be_positive():
    service, _authorizer, _catalog, renderer, _repository = use_case()

    with pytest.raises(InvalidPrintJob):
        service(CreateLabelJobCommand(store=HOME, user_id=7, variant_id=20, copies=0))

    assert renderer.calls == []
