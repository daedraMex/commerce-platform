from decimal import Decimal

import pytest
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction

from apps.catalog.media import prepare_for_store
from apps.catalog.models import Category, Media, Product, ProductMedia, ProductVariant
from apps.catalog.repositories import DjangoCatalogRepository, DjangoMediaFiles
from apps.catalog.services import (
    CatalogService,
    InvalidImageOrder,
    NewMedia,
    ProductImageNotFound,
    ProductImageRole,
    StoreMismatch,
)
from apps.shared.domain.store import StoreReference
from apps.stores.models import Store
from config.dependencies import get_catalog_service
from tests.images import image_bytes
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db


@pytest.fixture
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.MEDIA_BASE_URL = "https://media.example.com"
    return settings.MEDIA_ROOT


def make_store(slug):
    return Store.objects.create(slug=slug, name=slug.title())


def make_product(store):
    category = Category.objects.create(
        store=store,
        section=ensure_section(store),
        name="Frazada",
        slug="frazada",
        sku_code="FRZ",
        shape=Category.Shape.RECTANGLE,
    )
    return Product.objects.create(store=store, category=category, name="Blanket", slug="blanket")


def make_media(store, *, content_hash):
    return Media.objects.create(
        store=store,
        storage_key=f"stores/{store.pk}/media/{content_hash}.jpg",
        content_hash=content_hash,
        mime_type="image/jpeg",
        width=800,
        height=800,
    )


def new_media(store, *, content_hash):
    return NewMedia(
        content=b"image-bytes",
        content_hash=content_hash,
        storage_key=f"stores/{store.pk}/media/{content_hash}.jpg",
        mime_type="image/jpeg",
        width=800,
        height=800,
        metadata={"format": "JPEG", "bytes": 11},
        alt_text="A blanket",
    )


def test_media_creation_is_deduplicated_by_content_hash(media_root):
    home = make_store("home")
    service = get_catalog_service()
    prepared = prepare_for_store(
        home,
        SimpleUploadedFile("photo.jpg", image_bytes("JPEG"), content_type="image/jpeg"),
    )
    draft = NewMedia(
        content=prepared.content,
        content_hash=prepared.content_hash,
        storage_key=prepared.storage_key,
        mime_type=prepared.mime_type,
        width=prepared.width,
        height=prepared.height,
        metadata=prepared.metadata,
        alt_text="A blanket",
    )

    first = service.create_media(StoreReference(id=home.pk, slug=home.slug), draft)
    second = service.create_media(StoreReference(id=home.pk, slug=home.slug), draft)

    assert first.id == second.id
    assert Media.objects.filter(store=home).count() == 1
    assert len(list(media_root.rglob("*.jpg"))) == 1


def test_a_product_cannot_link_media_of_another_store(media_root):
    home = make_store("home")
    anime = make_store("anime")
    product = make_product(home)
    foreign_media = make_media(anime, content_hash="foreign")

    with pytest.raises(StoreMismatch):
        get_catalog_service().create_product_image(
            StoreReference(id=home.pk, slug=home.slug),
            product_id=product.pk,
            media_id=foreign_media.pk,
        )

    assert not ProductMedia.objects.exists()


def test_setting_a_main_retires_the_old_one_and_preserves_both_positions(media_root):
    home = make_store("home")
    product = make_product(home)
    first = make_media(home, content_hash="first")
    second = make_media(home, content_hash="second")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)

    gallery = service.upsert_product_image(
        store, product_id=product.pk, media_id=first.pk, role=ProductImageRole.GALLERY
    )
    old_main = service.set_main_product_image(store, product_id=product.pk, media_id=second.pk)
    promoted = service.set_main_product_image(store, product_id=product.pk, media_id=first.pk)

    old_main_row = ProductMedia.objects.get(pk=old_main.id)
    promoted_row = ProductMedia.objects.get(pk=promoted.id)
    assert promoted_row.pk == gallery.id
    assert promoted_row.role == ProductMedia.Role.MAIN
    assert promoted_row.is_active is True
    assert promoted_row.position == gallery.position
    assert old_main_row.is_active is False
    assert old_main_row.position == old_main.position
    assert (
        ProductMedia.objects.filter(
            product=product, role=ProductMedia.Role.MAIN, is_active=True
        ).count()
        == 1
    )


def test_upsert_reactivates_a_link_without_losing_its_position(media_root):
    home = make_store("home")
    product = make_product(home)
    media = make_media(home, content_hash="gallery")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)

    link = service.upsert_product_image(
        store, product_id=product.pk, media_id=media.pk, role=ProductImageRole.GALLERY
    )
    service.deactivate_product_image(store, image_id=link.id)
    restored = service.upsert_product_image(
        store, product_id=product.pk, media_id=media.pk, role=ProductImageRole.GALLERY
    )

    assert restored.id == link.id
    assert restored.position == link.position
    assert ProductMedia.objects.get(pk=link.id).is_active is True


def test_product_and_variant_lookup_are_scoped_to_the_store(media_root):
    home = make_store("home")
    anime = make_store("anime")
    product = make_product(home)
    variant = ProductVariant.objects.create(
        product=product,
        option_values={},
        sku="FRZ-001",
        price=Decimal("199.00"),
        cost=Decimal("80.00"),
    )
    service = get_catalog_service()

    home_store = StoreReference(id=home.pk, slug=home.slug)
    anime_store = StoreReference(id=anime.pk, slug=anime.slug)

    assert service.get_product(home_store, product.pk).id == product.pk
    assert service.get_variant(home_store, variant.pk).id == variant.pk
    assert service.get_product(anime_store, product.pk) is None
    assert service.get_variant(anime_store, variant.pk) is None


class FailingAddRepository(DjangoCatalogRepository):
    def add_product_image(self, image):
        raise RuntimeError("cannot save the new main")


def test_a_failure_while_setting_the_new_main_leaves_the_old_main_active(media_root):
    home = make_store("home")
    product = make_product(home)
    old_media = make_media(home, content_hash="old-main")
    new_media = make_media(home, content_hash="new-main")
    store = StoreReference(id=home.pk, slug=home.slug)

    old_main = get_catalog_service().set_main_product_image(
        store, product_id=product.pk, media_id=old_media.pk
    )
    failing = CatalogService(
        repository=FailingAddRepository(),
        files=DjangoMediaFiles(),
        transaction=transaction.atomic,
    )

    with pytest.raises(RuntimeError):
        failing.set_main_product_image(store, product_id=product.pk, media_id=new_media.pk)

    assert ProductMedia.objects.get(pk=old_main.id).is_active is True
    assert not ProductMedia.objects.filter(product=product, media=new_media).exists()


def test_two_set_main_calls_in_turn_leave_exactly_one_active_main(media_root):
    home = make_store("home")
    product = make_product(home)
    first_media = make_media(home, content_hash="first-main")
    second_media = make_media(home, content_hash="second-main")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)

    service.set_main_product_image(store, product_id=product.pk, media_id=first_media.pk)
    second = service.set_main_product_image(store, product_id=product.pk, media_id=second_media.pk)

    active_mains = ProductMedia.objects.filter(
        product=product, role=ProductMedia.Role.MAIN, is_active=True
    )
    assert active_mains.count() == 1
    assert active_mains.get().pk == second.id


def test_append_builds_an_ordered_carousel_with_one_active_cover(media_root):
    home = make_store("home")
    product = make_product(home)
    first = make_media(home, content_hash="first")
    second = make_media(home, content_hash="second")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)

    cover = service.append_to_carousel(store, product_id=product.pk, media_id=first.pk)
    appended = service.append_to_carousel(store, product_id=product.pk, media_id=second.pk)

    assert cover.role is ProductImageRole.MAIN
    assert cover.position == 1
    assert appended.role is ProductImageRole.GALLERY
    assert appended.position == 2
    assert ProductMedia.objects.get(pk=cover.id).is_active is True
    assert (
        ProductMedia.objects.filter(
            product=product, role=ProductMedia.Role.MAIN, is_active=True
        ).count()
        == 1
    )


def test_remove_keeps_the_link_and_promotes_the_next_cover(media_root):
    home = make_store("home")
    product = make_product(home)
    first = make_media(home, content_hash="first")
    second = make_media(home, content_hash="second")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)

    cover = service.append_to_carousel(store, product_id=product.pk, media_id=first.pk)
    appended = service.append_to_carousel(store, product_id=product.pk, media_id=second.pk)

    removed = service.remove_from_carousel(store, product_id=product.pk, media_id=first.pk)

    removed_row = ProductMedia.objects.get(pk=removed.id)
    promoted_row = ProductMedia.objects.get(pk=appended.id)
    assert removed_row.is_active is False
    assert removed_row.role == ProductMedia.Role.GALLERY
    assert promoted_row.role == ProductMedia.Role.MAIN
    assert promoted_row.is_active is True
    assert promoted_row.position == 2
    assert Media.objects.filter(pk__in=[first.pk, second.pk]).count() == 2
    assert ProductMedia.objects.filter(product=product).count() == 2
    assert cover.id == removed.id


def test_append_reactivates_a_removed_link_at_the_end(media_root):
    home = make_store("home")
    product = make_product(home)
    first = make_media(home, content_hash="first")
    second = make_media(home, content_hash="second")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)

    cover = service.append_to_carousel(store, product_id=product.pk, media_id=first.pk)
    returned = service.append_to_carousel(store, product_id=product.pk, media_id=second.pk)
    service.remove_from_carousel(store, product_id=product.pk, media_id=first.pk)

    restored = service.append_to_carousel(store, product_id=product.pk, media_id=first.pk)

    assert restored.id == cover.id
    assert restored.role is ProductImageRole.GALLERY
    assert restored.position == 3
    assert ProductMedia.objects.filter(product=product).count() == 2
    assert ProductMedia.objects.get(pk=returned.id).role == ProductMedia.Role.MAIN


def test_remove_rejects_a_media_that_is_not_linked(media_root):
    home = make_store("home")
    product = make_product(home)
    media = make_media(home, content_hash="unlinked")
    store = StoreReference(id=home.pk, slug=home.slug)

    with pytest.raises(ProductImageNotFound):
        get_catalog_service().remove_from_carousel(store, product_id=product.pk, media_id=media.pk)


def prepared_draft(store, *, color):
    prepared = prepare_for_store(
        store,
        SimpleUploadedFile(
            "photo.jpg", image_bytes("JPEG", color=color), content_type="image/jpeg"
        ),
    )
    return NewMedia(
        content=prepared.content,
        content_hash=prepared.content_hash,
        storage_key=prepared.storage_key,
        mime_type=prepared.mime_type,
        width=prepared.width,
        height=prepared.height,
        metadata=prepared.metadata,
        alt_text="A blanket",
    )


def test_create_media_reuses_the_media_a_concurrent_request_already_created(media_root):
    home = make_store("home")
    store = StoreReference(id=home.pk, slug=home.slug)
    repository = DjangoCatalogRepository()
    service = CatalogService(
        repository=repository,
        files=DjangoMediaFiles(),
        transaction=transaction.atomic,
    )
    draft = prepared_draft(home, color=(10, 20, 30))
    first = service.create_media(store, draft)

    original_lookup = repository.media_by_content_hash
    misses = {"remaining": 1}

    def racing_lookup(store_id, content_hash):
        if misses["remaining"]:
            misses["remaining"] -= 1
            return None
        return original_lookup(store_id, content_hash)

    repository.media_by_content_hash = racing_lookup

    with transaction.atomic():
        second = service.create_media(store, draft)
        after = service.create_media(store, prepared_draft(home, color=(40, 50, 60)))

    assert second.id == first.id
    assert after.id != first.id
    assert Media.objects.filter(store=home).count() == 2


def test_reorder_renumbers_the_carousel_and_moves_the_cover_without_deleting(media_root):
    home = make_store("home")
    product = make_product(home)
    first = make_media(home, content_hash="first")
    second = make_media(home, content_hash="second")
    third = make_media(home, content_hash="third")
    retired_media = make_media(home, content_hash="retired")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)

    cover = service.append_to_carousel(store, product_id=product.pk, media_id=first.pk)
    middle = service.append_to_carousel(store, product_id=product.pk, media_id=second.pk)
    last = service.append_to_carousel(store, product_id=product.pk, media_id=third.pk)
    retired = service.append_to_carousel(store, product_id=product.pk, media_id=retired_media.pk)
    service.remove_from_carousel(store, product_id=product.pk, media_id=retired_media.pk)
    link_count = ProductMedia.objects.filter(product=product).count()

    service.reorder_carousel(
        store,
        product_id=product.pk,
        image_ids=[last.id, cover.id, middle.id],
    )

    assert ProductMedia.objects.get(pk=last.id).position == 1
    assert ProductMedia.objects.get(pk=last.id).role == ProductMedia.Role.MAIN
    assert ProductMedia.objects.get(pk=cover.id).position == 2
    assert ProductMedia.objects.get(pk=cover.id).role == ProductMedia.Role.GALLERY
    assert ProductMedia.objects.get(pk=middle.id).position == 3
    assert ProductMedia.objects.get(pk=retired.id).is_active is False
    assert (
        ProductMedia.objects.filter(
            product=product, role=ProductMedia.Role.MAIN, is_active=True
        ).count()
        == 1
    )
    assert ProductMedia.objects.filter(product=product).count() == link_count
    assert (
        Media.objects.filter(pk__in=[first.pk, second.pk, third.pk, retired_media.pk]).count() == 4
    )


def test_reorder_rejects_an_incomplete_list_and_leaves_the_order_unchanged(media_root):
    home = make_store("home")
    product = make_product(home)
    first = make_media(home, content_hash="first-reject")
    second = make_media(home, content_hash="second-reject")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)
    cover = service.append_to_carousel(store, product_id=product.pk, media_id=first.pk)
    gallery = service.append_to_carousel(store, product_id=product.pk, media_id=second.pk)

    with pytest.raises(InvalidImageOrder):
        service.reorder_carousel(store, product_id=product.pk, image_ids=[gallery.id])

    assert ProductMedia.objects.get(pk=cover.id).position == 1
    assert ProductMedia.objects.get(pk=cover.id).role == ProductMedia.Role.MAIN
    assert ProductMedia.objects.get(pk=gallery.id).position == 2


def make_user():
    return get_user_model().objects.create_user(email="ana@example.com", password="s3cret-pass")


def product_log_entries(product):
    return LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(Product),
        object_id=str(product.pk),
    )


def test_removing_a_published_products_last_cover_unpublishes_it_and_is_audited(media_root):
    home = make_store("home")
    product = make_product(home)
    Product.objects.filter(pk=product.pk).update(is_published=True)
    media = make_media(home, content_hash="only-cover")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)
    user = make_user()
    service.append_to_carousel(store, product_id=product.pk, media_id=media.pk)

    service.remove_from_carousel(store, product_id=product.pk, media_id=media.pk, actor_id=user.pk)

    product.refresh_from_db()
    assert product.is_published is False
    assert product.is_active is True
    entry = product_log_entries(product).get()
    assert entry.user_id == user.pk
    assert entry.action_flag == CHANGE
    assert "is_published" in entry.get_change_message()


def test_deactivating_a_published_products_main_image_unpublishes_it(media_root):
    home = make_store("home")
    product = make_product(home)
    Product.objects.filter(pk=product.pk).update(is_published=True)
    media = make_media(home, content_hash="deactivate-cover")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)
    user = make_user()
    cover = service.append_to_carousel(store, product_id=product.pk, media_id=media.pk)

    service.deactivate_product_image(store, image_id=cover.id, actor_id=user.pk)

    product.refresh_from_db()
    assert product.is_published is False
    assert product_log_entries(product).filter(user_id=user.pk).exists()


def test_removing_the_cover_with_another_image_keeps_the_product_published(media_root):
    home = make_store("home")
    product = make_product(home)
    Product.objects.filter(pk=product.pk).update(is_published=True)
    first = make_media(home, content_hash="cover-keep")
    second = make_media(home, content_hash="gallery-keep")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)
    user = make_user()
    service.append_to_carousel(store, product_id=product.pk, media_id=first.pk)
    gallery = service.append_to_carousel(store, product_id=product.pk, media_id=second.pk)

    service.remove_from_carousel(store, product_id=product.pk, media_id=first.pk, actor_id=user.pk)

    product.refresh_from_db()
    promoted = ProductMedia.objects.get(pk=gallery.id)
    assert product.is_published is True
    assert promoted.role == ProductMedia.Role.MAIN
    assert promoted.is_active is True
    assert not product_log_entries(product).exists()


def test_setting_another_main_image_keeps_the_product_published(media_root):
    home = make_store("home")
    product = make_product(home)
    Product.objects.filter(pk=product.pk).update(is_published=True)
    first = make_media(home, content_hash="cover-replace")
    second = make_media(home, content_hash="new-cover")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)
    service.append_to_carousel(store, product_id=product.pk, media_id=first.pk)
    service.append_to_carousel(store, product_id=product.pk, media_id=second.pk)

    service.set_main_product_image(store, product_id=product.pk, media_id=second.pk)

    product.refresh_from_db()
    assert product.is_published is True
    assert not product_log_entries(product).exists()


def test_reordering_a_published_products_carousel_keeps_it_published(media_root):
    home = make_store("home")
    product = make_product(home)
    Product.objects.filter(pk=product.pk).update(is_published=True)
    first = make_media(home, content_hash="reorder-cover")
    second = make_media(home, content_hash="reorder-gallery")
    service = get_catalog_service()
    store = StoreReference(id=home.pk, slug=home.slug)
    user = make_user()
    cover = service.append_to_carousel(store, product_id=product.pk, media_id=first.pk)
    gallery = service.append_to_carousel(store, product_id=product.pk, media_id=second.pk)

    service.reorder_carousel(
        store,
        product_id=product.pk,
        image_ids=[gallery.id, cover.id],
        actor_id=user.pk,
    )

    product.refresh_from_db()
    assert product.is_published is True
    assert ProductMedia.objects.get(pk=gallery.id).role == ProductMedia.Role.MAIN
    assert not product_log_entries(product).exists()


def test_removing_one_stores_cover_does_not_unpublish_another_stores_product(media_root):
    home = make_store("home")
    anime = make_store("anime")
    home_product = make_product(home)
    anime_product = make_product(anime)
    Product.objects.filter(pk__in=[home_product.pk, anime_product.pk]).update(is_published=True)
    home_media = make_media(home, content_hash="home-cover")
    anime_media = make_media(anime, content_hash="anime-cover")
    service = get_catalog_service()
    user = make_user()
    service.append_to_carousel(
        StoreReference(id=home.pk, slug=home.slug),
        product_id=home_product.pk,
        media_id=home_media.pk,
    )
    service.append_to_carousel(
        StoreReference(id=anime.pk, slug=anime.slug),
        product_id=anime_product.pk,
        media_id=anime_media.pk,
    )

    service.remove_from_carousel(
        StoreReference(id=home.pk, slug=home.slug),
        product_id=home_product.pk,
        media_id=home_media.pk,
        actor_id=user.pk,
    )

    home_product.refresh_from_db()
    anime_product.refresh_from_db()
    assert home_product.is_published is False
    assert anime_product.is_published is True
    assert not product_log_entries(anime_product).exists()
