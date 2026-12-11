"""Staff catalog commands shared by the Quetzal create and edit endpoints.

The catalog is a CRUD module (AGENTS.md), so these are plain Django writes that use
the catalog models and rules. Every command filters by the request's store and lets
the model rules reject invalid attributes, option values, packs and prices.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models, transaction

from apps.catalog.models import Category, Design, Product, ProductVariant, Supplier
from apps.catalog.rules import slugify
from apps.shared.domain.exceptions import NotFoundError

PLACEHOLDER_SUPPLIER_NAME = "Por definir"
DEFAULT_COST = Decimal("0.00")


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


def _design_for(store, name):
    supplier = Supplier.objects.filter(store_id=store.id, name=PLACEHOLDER_SUPPLIER_NAME).first()
    if supplier is None:
        supplier = Supplier.objects.create(store_id=store.id, name=PLACEHOLDER_SUPPLIER_NAME)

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


def create_product(store, *, category, name, description="", attributes=None, variants):
    """Create a product and its first variants in one transaction."""
    with transaction.atomic():
        category_row = _active_category(store, category)
        design = _design_for(store, name)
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


def update_product(store, product, *, name=None, description=None, attributes=None, is_active=None):
    """Edit the editable product fields; the store and the category never change."""
    if name is not None:
        product.name = name
    if description is not None:
        product.description = description
    if attributes is not None:
        product.attributes = attributes
    if is_active is not None:
        product.is_active = is_active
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
