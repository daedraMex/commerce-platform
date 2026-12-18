"""Django implementations of the catalog service's ports (ADR-0028)."""

from django.contrib.admin.models import CHANGE, LogEntry
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.catalog.media import PreparedMedia, save_prepared_media
from apps.catalog.models import Media, Product, ProductMedia, ProductVariant
from apps.catalog.services import (
    CategoryReference,
    MediaRecord,
    NewMedia,
    NewProductImage,
    ProductImageRecord,
    ProductImageRole,
    ProductRecord,
    VariantRecord,
)


def _media_record(row):
    return MediaRecord(
        id=row.pk,
        store_id=row.store_id,
        storage_key=row.storage_key,
        content_hash=row.content_hash,
        mime_type=row.mime_type,
        alt_text=row.alt_text,
        width=row.width,
        height=row.height,
        metadata=row.metadata,
    )


def _product_record(row):
    return ProductRecord(
        id=row.pk,
        store_id=row.store_id,
        name=row.name,
        slug=row.slug,
        category=CategoryReference(
            id=row.category_id,
            shape=row.category.shape,
            option_schema=tuple(row.category.option_schema or ()),
        ),
    )


def _variant_record(row):
    category = row.product.category
    return VariantRecord(
        id=row.pk,
        store_id=row.store_id,
        product_id=row.product_id,
        sku=row.sku,
        option_values=row.option_values,
        label_code=row.label_code,
        category_label_format=category.label_format,
        option_schema=tuple(category.option_schema or ()),
        product_name=row.product.name,
    )


_MEDIA_UNIQUE_CONSTRAINTS = {
    "catalog_media_store_content_hash_unique",
    "catalog_media_storage_key_key",
}


def _is_duplicate_media(error):
    cause = error.__cause__
    constraint = getattr(getattr(cause, "diag", None), "constraint_name", None)
    if constraint in _MEDIA_UNIQUE_CONSTRAINTS:
        return True
    message = str(error)
    if any(name in message for name in _MEDIA_UNIQUE_CONSTRAINTS):
        return True
    return "UNIQUE constraint failed" in message and (
        "content_hash" in message or "storage_key" in message
    )


def _image_record(row):
    return ProductImageRecord(
        id=row.pk,
        store_id=row.product.store_id,
        product_id=row.product_id,
        media_id=row.media_id,
        variant_id=row.variant_id,
        role=ProductImageRole(row.role),
        position=row.position,
        is_active=row.is_active,
    )


def _record_product_unpublished(actor_id, product):
    if actor_id is None:
        return
    detail = {
        "fields": ["is_published"],
        "is_published": {"old": True, "new": False},
    }
    LogEntry.objects.log_actions(actor_id, [product], CHANGE, [{"changed": detail}])


class DjangoCatalogRepository:
    """Read and write catalog rows, filtering every query by store."""

    def lock_product(self, store_id: int, product_id: int) -> None:
        Product.objects.select_for_update().filter(pk=product_id, store_id=store_id).exists()

    def media_by_content_hash(self, store_id: int, content_hash: str) -> MediaRecord | None:
        row = Media.objects.filter(store_id=store_id, content_hash=content_hash).first()
        return _media_record(row) if row is not None else None

    def media_by_id(self, store_id: int, media_id: int) -> MediaRecord | None:
        row = Media.objects.filter(pk=media_id, store_id=store_id).first()
        return _media_record(row) if row is not None else None

    def add_media(self, store_id: int, media: NewMedia) -> MediaRecord:
        try:
            # The savepoint keeps the caller's transaction usable if a concurrent
            # request already inserted the same content.
            with transaction.atomic():
                row = Media.objects.create(
                    store_id=store_id,
                    storage_key=media.storage_key,
                    content_hash=media.content_hash,
                    mime_type=media.mime_type,
                    alt_text=media.alt_text,
                    width=media.width,
                    height=media.height,
                    metadata=media.metadata,
                )
        except IntegrityError as error:
            if not _is_duplicate_media(error):
                raise
            existing = Media.objects.filter(
                store_id=store_id, content_hash=media.content_hash
            ).first()
            if existing is None:
                raise
            return _media_record(existing)
        return _media_record(row)

    def get_product(self, store_id: int, product_id: int) -> ProductRecord | None:
        row = (
            Product.objects.filter(pk=product_id, store_id=store_id)
            .select_related("category")
            .first()
        )
        return _product_record(row) if row is not None else None

    def get_variant(self, store_id: int, variant_id: int) -> VariantRecord | None:
        row = (
            ProductVariant.objects.filter(pk=variant_id, store_id=store_id)
            .select_related("product__category")
            .first()
        )
        return _variant_record(row) if row is not None else None

    def lock_variant(self, store_id: int, variant_id: int) -> VariantRecord | None:
        row = (
            ProductVariant.objects.select_for_update()
            .filter(pk=variant_id, store_id=store_id)
            .select_related("product__category")
            .first()
        )
        return _variant_record(row) if row is not None else None

    def label_code_exists(self, code: str) -> bool:
        return ProductVariant.objects.filter(label_code__iexact=code).exists()

    def save_label_code(self, variant_id: int, code: str) -> bool:
        try:
            # The savepoint keeps the outer transaction usable after a collision.
            with transaction.atomic():
                updated = ProductVariant.objects.filter(pk=variant_id, label_code="").update(
                    label_code=code
                )
        except IntegrityError:
            return False
        return updated == 1

    def get_product_image(self, image_id: int) -> ProductImageRecord | None:
        row = ProductMedia.objects.filter(pk=image_id).select_related("product").first()
        return _image_record(row) if row is not None else None

    def find_product_image(self, product_id: int, media_id: int) -> ProductImageRecord | None:
        row = ProductMedia.objects.filter(product_id=product_id, media_id=media_id).first()
        return _image_record(row) if row is not None else None

    def product_images(self, product_id: int) -> list[ProductImageRecord]:
        rows = (
            ProductMedia.objects.filter(product_id=product_id)
            .select_related("product")
            .order_by("position", "pk")
        )
        return [_image_record(row) for row in rows]

    def product_images_for_media(self, store_id: int, media_id: int) -> list[ProductImageRecord]:
        rows = (
            ProductMedia.objects.filter(media_id=media_id, product__store_id=store_id)
            .select_related("product")
            .order_by("product_id", "position", "pk")
        )
        return [_image_record(row) for row in rows]

    def active_main_image(self, product_id: int) -> ProductImageRecord | None:
        row = ProductMedia.objects.filter(
            product_id=product_id,
            role=ProductMedia.Role.MAIN,
            is_active=True,
        ).first()
        return _image_record(row) if row is not None else None

    def active_product_images(self, product_id: int) -> list[ProductImageRecord]:
        rows = (
            ProductMedia.objects.filter(
                product_id=product_id,
                is_active=True,
            )
            .select_related("product")
            .order_by("position", "pk")
        )
        return [_image_record(row) for row in rows]

    def add_product_image(self, image: NewProductImage) -> ProductImageRecord:
        row = ProductMedia.objects.create(
            product_id=image.product_id,
            media_id=image.media_id,
            variant_id=image.variant_id,
            role=image.role.value,
            position=image.position,
        )
        return _image_record(row)

    def save_product_image(self, image: ProductImageRecord) -> ProductImageRecord:
        row = ProductMedia.objects.select_related("product").get(pk=image.id)
        row.variant_id = image.variant_id
        row.role = image.role.value
        row.position = image.position
        row.is_active = image.is_active
        row.save(update_fields=["variant", "role", "position", "is_active"])
        return _image_record(row)

    def unpublish_product(self, product_id: int, *, actor_id: int | None = None) -> bool:
        updated = Product.objects.filter(pk=product_id, is_published=True).update(
            is_published=False,
            updated_at=timezone.now(),
        )
        if not updated:
            return False
        _record_product_unpublished(actor_id, Product.objects.get(pk=product_id))
        return True


class DjangoMediaFiles:
    """Write media bytes and their renditions with the catalog media pipeline."""

    def store(self, media: NewMedia) -> None:
        save_prepared_media(
            PreparedMedia(
                content=media.content,
                content_hash=media.content_hash,
                storage_key=media.storage_key,
                mime_type=media.mime_type,
                width=media.width,
                height=media.height,
                metadata=media.metadata,
            )
        )
