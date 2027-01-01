"""Staff catalog commands shared by the Quetzal create and edit endpoints.

The catalog is a CRUD module (AGENTS.md), so these are plain Django writes that use
the catalog models and rules. Every command filters by the request's store and lets
the model rules reject invalid attributes, option values, packs and prices.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

from apps.catalog.models import (
    Category,
    Design,
    Product,
    ProductMedia,
    ProductVariant,
    Section,
    Supplier,
)
from apps.catalog.rules import slugify
from apps.shared.domain.exceptions import DomainError, NotFoundError
from apps.stores.services import lock_store

PLACEHOLDER_SUPPLIER_NAME = "Por definir"
DEFAULT_COST = Decimal("0.00")


class SupplierNameReserved(DomainError):
    """A supplier cannot take the placeholder supplier's reserved name."""

    code = "supplier_name_reserved"


class CategorySkuCodeTaken(DomainError):
    """A category's SKU prefix is unique per store, even among inactive categories."""

    code = "category_sku_code_taken"


class CategoryNameTaken(DomainError):
    """A category's name or slug is unique per store."""

    code = "category_name_taken"


def _full_save(instance):
    instance.full_clean()
    instance.save()


def _save_variant(variant):
    # A variant generates its SKU in clean(); saving through the base model keeps that
    # from running a second time while _state.adding is still true and SKU is now set.
    variant.full_clean()
    models.Model.save(variant)


def _active_category(store, category_slug):
    category = Category.objects.filter(
        store_id=store.id,
        slug=category_slug,
        is_active=True,
    ).first()
    if category is None:
        raise ValidationError({"category": "No active category matches that slug in this store."})
    return category


def _category_with_same_name(store, name, slug, exclude_id=None):
    normalized = " ".join((name or "").split()).casefold()
    categories = Category.objects.filter(store_id=store.id)
    if exclude_id is not None:
        categories = categories.exclude(pk=exclude_id)
    for category in categories.only("name", "slug"):
        if category.slug == slug:
            return category
        if " ".join((category.name or "").split()).casefold() == normalized:
            return category
    return None


def _require_unique_category_name(store, name, slug, exclude_id=None):
    if _category_with_same_name(store, name, slug, exclude_id=exclude_id) is not None:
        raise CategoryNameTaken("A category with this name or slug already exists in this store.")


def _require_unique_category_sku_code(store, sku_code):
    if Category.objects.filter(store_id=store.id, sku_code__iexact=sku_code).exists():
        raise CategorySkuCodeTaken("Another category of this store already uses this SKU code.")


def _active_section(store, section_slug):
    section = Section.objects.filter(
        store_id=store.id,
        slug=section_slug,
        is_active=True,
    ).first()
    if section is None:
        raise ValidationError({"section": "No active section matches that slug in this store."})
    return section


def create_category(
    store, *, name, section, sku_code, shape, label_format, options=None, attributes=None
):
    """Create a category of this store after its name and SKU prefix are unique.

    The SKU prefix is checked ignoring case and including inactive categories: a
    deactivated category may still have labels printed with that prefix, so it is never
    reused. Category.clean() then validates the option and attribute schemas and the SKU
    overlap with the store's other categories.
    """
    sku_code = (sku_code or "").strip().upper()
    slug = slugify(name)
    if not slug:
        raise ValidationError({"name": "Add a name that can produce a slug."})

    with transaction.atomic():
        lock_store(store.id)
        section_row = _active_section(store, section)
        _require_unique_category_name(store, name, slug)
        _require_unique_category_sku_code(store, sku_code)
        category = Category(
            store_id=store.id,
            section=section_row,
            name=name,
            slug=slug,
            sku_code=sku_code,
            shape=shape,
            label_format=label_format,
            option_schema=options or [],
            attribute_schema=attributes or [],
            is_active=True,
        )
        _full_save(category)
        return category


def update_category(store, category, *, name=None, section=None, options=None):
    """Edit a category's name, section or option schema.

    The name keeps the same per-store uniqueness rule as creation, ignoring the
    category itself, so rename-in-place stays allowed. Category.clean() validates the
    option schema change against the category's variants.
    """
    with transaction.atomic():
        lock_store(store.id)
        section_row = _active_section(store, section) if section is not None else None
        if name is not None:
            _require_unique_category_name(store, name, category.slug, exclude_id=category.id)
            category.name = name
        if section_row is not None:
            category.section = section_row
        if options is not None:
            category.option_schema = options
        _full_save(category)
        return category


def _placeholder_supplier(store):
    supplier = Supplier.objects.filter(store_id=store.id, name=PLACEHOLDER_SUPPLIER_NAME).first()
    if supplier is None:
        supplier = Supplier.objects.create(store_id=store.id, name=PLACEHOLDER_SUPPLIER_NAME)
    return supplier


def _supplier_for_create(store, supplier_id):
    """The chosen active supplier of this store, or the placeholder when none is chosen."""
    if supplier_id is None:
        return _placeholder_supplier(store)
    supplier = Supplier.objects.filter(
        store_id=store.id,
        pk=supplier_id,
        is_active=True,
    ).first()
    if supplier is None:
        raise ValidationError({"supplier": "No active supplier matches this id in this store."})
    return supplier


def _normalize_supplier_name(name):
    return " ".join((name or "").split())


def _same_supplier_name(left, right):
    return _normalize_supplier_name(left).casefold() == _normalize_supplier_name(right).casefold()


def create_supplier(store, *, name):
    """Create or reuse a supplier of this store, ignoring case and spacing.

    The store row is locked so two concurrent entries cannot both create the same
    supplier. It returns the supplier and whether it was created (201) or reused
    (200). The placeholder "Por definir" is reserved and never user-created.
    """
    normalized = _normalize_supplier_name(name)
    if not normalized:
        raise ValidationError({"name": "Add a supplier name."})
    if _same_supplier_name(normalized, PLACEHOLDER_SUPPLIER_NAME):
        raise SupplierNameReserved(f'The supplier name "{PLACEHOLDER_SUPPLIER_NAME}" is reserved.')

    with transaction.atomic():
        lock_store(store.id)
        existing = next(
            (
                supplier
                for supplier in Supplier.objects.filter(store_id=store.id).order_by(
                    "-is_active", "id"
                )
                if _same_supplier_name(supplier.name, normalized)
            ),
            None,
        )
        if existing is not None:
            if not existing.is_active:
                existing.is_active = True
                _full_save(existing)
            return existing, False

        supplier = Supplier(store_id=store.id, name=normalized, is_active=True)
        _full_save(supplier)
        return supplier, True


def _design_for(store, name, supplier):
    normalized = " ".join((name or "").split())
    design = Design.objects.filter(
        store_id=store.id,
        supplier=supplier,
        supplier_design_name__iexact=normalized,
    ).first()
    if design is not None:
        return design

    design = Design(
        store_id=store.id,
        supplier=supplier,
        name=name,
        supplier_design_name=normalized,
    )
    design.save()
    return design


def _unique_product_slug(store, name, used=None):
    base = slugify(name)
    if not base:
        raise ValidationError({"name": "Add a name that can produce a slug."})
    if used is None:
        used = set(Product.objects.filter(store_id=store.id).values_list("slug", flat=True))
    candidate = base
    number = 2
    while candidate in used:
        candidate = f"{base}-{number}"
        number += 1
    used.add(candidate)
    return candidate


def _variant_from_input(product, entry):
    return ProductVariant(
        product=product,
        store_id=product.store_id,
        option_values=entry["option_values"],
        price=entry["price"],
        compare_at_price=entry.get("compare_at_price"),
        cost=entry.get("cost") or DEFAULT_COST,
    )


def create_product(
    store,
    *,
    category,
    name,
    description="",
    attributes=None,
    variants,
    supplier=None,
):
    """Create a product and its first variants in one transaction."""
    with transaction.atomic():
        category_row = _active_category(store, category)
        design = _design_for(store, name, _supplier_for_create(store, supplier))
        product = Product(
            store_id=store.id,
            category=category_row,
            design=design,
            name=name,
            slug=_unique_product_slug(store, name),
            description=description or "",
            attributes=attributes or {},
            is_active=True,
        )
        _full_save(product)
        for entry in variants:
            _save_variant(_variant_from_input(product, entry))
        return product


def add_variant(store, product, entry):
    """Add one more variant to an existing product, generating its SKU."""
    if product.design_id is None:
        raise ValidationError(
            {"option_values": "This product has no design, so its SKU cannot be generated."}
        )
    variant = _variant_from_input(product, entry)
    _save_variant(variant)
    return variant


def _has_approved_cover(product_id):
    """The product has the active main image publishing requires."""
    return ProductMedia.objects.filter(
        product_id=product_id,
        role=ProductMedia.Role.MAIN,
        is_active=True,
    ).exists()


def _require_approved_covers(products):
    missing = [product.name for product in products if not _has_approved_cover(product.pk)]
    if missing:
        names = ", ".join(sorted(missing))
        raise ValidationError(
            {
                "is_published": (
                    f"A product needs an approved cover before it can be published: {names}."
                )
            }
        )


def set_products_published(store, product_ids, *, is_published=True):
    """Publish or unpublish one or several products of the store in one action."""
    ids = list(dict.fromkeys(product_ids))
    with transaction.atomic():
        products = list(Product.objects.select_for_update().filter(store_id=store.id, pk__in=ids))
        found = {product.pk for product in products}
        if any(product_id not in found for product_id in ids):
            raise NotFoundError("No product matches this id in this store.")
        if is_published:
            _require_approved_covers(products)

        by_id = {product.pk: product for product in products}
        ordered = [by_id[product_id] for product_id in ids]
        changed = [product.pk for product in ordered if product.is_published != is_published]
        if changed:
            Product.objects.filter(pk__in=changed).update(
                is_published=is_published,
                updated_at=timezone.now(),
            )
            for product in ordered:
                product.is_published = is_published
        return ordered


def update_product(
    store,
    product,
    *,
    name=None,
    description=None,
    attributes=None,
    is_active=None,
    is_published=None,
):
    """Edit the editable product fields; the store and the category never change."""
    if name is not None:
        product.name = name
    if description is not None:
        product.description = description
    if attributes is not None:
        product.attributes = attributes
    if is_active is not None:
        product.is_active = is_active
    if is_published is not None:
        if is_published:
            _require_approved_covers([product])
        product.is_published = is_published
    _full_save(product)
    return product


def update_variant_prices(store, product, entries):
    """Update prices of this product's variants; SKUs and option values never change."""
    variants = {
        variant.id: variant
        for variant in ProductVariant.objects.filter(product=product, store_id=store.id)
    }
    updated = []
    for entry in entries:
        variant = variants.get(entry["id"])
        if variant is None:
            raise ValidationError(
                {"variants": f"Variant {entry['id']} does not belong to this product."}
            )
        for field in ("price", "compare_at_price", "cost"):
            if field in entry:
                setattr(variant, field, entry[field])
        _save_variant(variant)
        updated.append(variant)
    return updated


def deactivate_variant(store, product, variant_id):
    """Retire a variant without deleting it."""
    variant = ProductVariant.objects.filter(
        pk=variant_id,
        product=product,
        store_id=store.id,
    ).first()
    if variant is None:
        raise NotFoundError("No variant matches this id for this product.")
    if not variant.is_active:
        return variant
    variant.is_active = False
    _save_variant(variant)
    return variant
