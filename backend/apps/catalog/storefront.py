"""Queries for the public storefront catalog payloads."""

from django.db.models import Exists, OuterRef, Prefetch

from apps.catalog.models import Collection, Product, ProductVariant, Section


def active_variants():
    """The active variants a product response returns, with their product and section loaded."""
    return (
        ProductVariant.objects.filter(is_active=True)
        .select_related("product", "product__category", "product__category__section")
        .order_by("sku")
    )


def public_products(store_id):
    """Published, active products of a store in an active category and section."""
    return Product.objects.filter(
        store_id=store_id,
        is_published=True,
        is_active=True,
        category__is_active=True,
        category__section__is_active=True,
        variants__is_active=True,
    ).distinct()


def visible_products(store_id):
    """Publicly visible products with the relations their public payloads need."""
    return (
        public_products(store_id)
        .select_related("category", "category__section")
        .prefetch_related(Prefetch("variants", queryset=active_variants()))
    )


def visible_sections(store_id):
    """The store's active sections that have at least one publicly visible product."""
    visible_section_products = Product.objects.filter(
        store_id=store_id,
        category__section_id=OuterRef("pk"),
        is_published=True,
        is_active=True,
        category__is_active=True,
        variants__is_active=True,
    )
    return Section.objects.filter(store_id=store_id, is_active=True).filter(
        Exists(visible_section_products)
    )


def visible_collections_for_section(section):
    """The store's active collections with a publicly visible product of the section."""
    products = public_products(section.store_id).filter(category__section_id=section.pk)
    return (
        Collection.objects.filter(
            store_id=section.store_id,
            is_active=True,
            memberships__product__in=products,
        )
        .distinct()
        .order_by("name")
    )
