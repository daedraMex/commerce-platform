import importlib

import pytest
from django.apps import apps as global_apps
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.catalog.models import Category, Media, Product, ProductMedia, Supplier
from apps.stores.models import Store
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

MIGRATION_MODULE = "apps.catalog.migrations.0010_product_is_published"


def migration_module():
    return importlib.import_module(MIGRATION_MODULE)


def make_store(slug):
    return Store.objects.create(slug=slug, name=slug.title())


def make_category(store):
    return Category.objects.create(
        store=store,
        section=ensure_section(store),
        name="Frazada",
        sku_code="FRZ",
        shape=Category.Shape.RECTANGLE,
        option_schema=[],
        attribute_schema=[],
    )


def make_product(store, category, name, *, is_active=True):
    Supplier.objects.create(store=store, name=f"Supplier {name}")
    return Product.objects.create(
        store=store,
        category=category,
        name=name,
        is_active=is_active,
    )


def add_image(product, store, *, role=ProductMedia.Role.MAIN, is_active=True, suffix=None):
    suffix = suffix or f"product-{product.pk}-{role}-{is_active}"
    media = Media.objects.create(
        store=store,
        storage_key=f"stores/{store.pk}/media/{suffix}.jpg",
        content_hash=f"{store.pk}-{suffix}",
        mime_type="image/jpeg",
        width=800,
        height=600,
    )
    return ProductMedia.objects.create(
        product=product,
        media=media,
        role=role,
        is_active=is_active,
    )


def test_the_migration_publishes_only_active_products_with_an_approved_cover():
    home = make_store("home")
    anime = make_store("anime")
    home_category = make_category(home)
    anime_category = make_category(anime)

    covered = make_product(home, home_category, "Covered")
    add_image(covered, home)
    inactive_product = make_product(home, home_category, "Inactive product", is_active=False)
    add_image(inactive_product, home)
    no_image = make_product(home, home_category, "No image")
    gallery_only = make_product(home, home_category, "Gallery only")
    add_image(gallery_only, home, role=ProductMedia.Role.GALLERY)
    inactive_main = make_product(home, home_category, "Inactive main")
    add_image(inactive_main, home, is_active=False)
    anime_covered = make_product(anime, anime_category, "Anime covered")
    add_image(anime_covered, anime)

    Product.objects.update(is_published=False)

    migration_module().publish_products_with_cover(global_apps, None)

    published = set(Product.objects.filter(is_published=True).values_list("name", flat=True))
    assert published == {"Covered", "Anime covered"}
    assert Product.objects.get(pk=no_image.pk).is_published is False
    assert Product.objects.get(pk=gallery_only.pk).is_published is False
    assert Product.objects.get(pk=inactive_main.pk).is_published is False
    assert Product.objects.get(pk=inactive_product.pk).is_published is False


def test_the_migration_reverse_unpublishes_every_product():
    home = make_store("home")
    category = make_category(home)
    product = make_product(home, category, "Covered")
    add_image(product, home)
    Product.objects.filter(pk=product.pk).update(is_published=True)

    migration_module().unpublish_all_products(global_apps, None)

    product.refresh_from_db()
    assert product.is_published is False


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_the_migration_runs_from_the_previous_state_and_publishes_covered_products():
    before = ("catalog", "0009_productvariant_label_code")
    after = ("catalog", "0011_catalog_section")

    executor = MigrationExecutor(connection)
    executor.migrate([before])
    old_apps = executor.loader.project_state([before]).apps
    old_store = old_apps.get_model("stores", "Store").objects.create(slug="home", name="Home")
    old_category = old_apps.get_model("catalog", "Category").objects.create(
        store_id=old_store.pk,
        name="Frazada",
        slug="frazada",
        sku_code="FRZ",
        shape="rectangle",
        option_schema=[],
        attribute_schema=[],
    )
    old_supplier = old_apps.get_model("catalog", "Supplier").objects.create(
        store_id=old_store.pk,
        name="Beka",
    )
    old_design = old_apps.get_model("catalog", "Design").objects.create(
        store_id=old_store.pk,
        supplier_id=old_supplier.pk,
        number=1,
        name="Termica",
        supplier_design_name="TERMICA",
    )
    old_product = old_apps.get_model("catalog", "Product").objects.create(
        store_id=old_store.pk,
        category_id=old_category.pk,
        design_id=old_design.pk,
        name="Covered",
        slug="covered",
        is_active=True,
    )
    old_media = old_apps.get_model("catalog", "Media").objects.create(
        store_id=old_store.pk,
        storage_key="stores/1/media/covered.jpg",
        content_hash="covered",
        mime_type="image/jpeg",
        width=800,
        height=600,
    )
    old_apps.get_model("catalog", "ProductMedia").objects.create(
        product_id=old_product.pk,
        media_id=old_media.pk,
        role="main",
        position=1,
        is_active=True,
    )

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([after])

    migrated_product = executor.loader.project_state([after]).apps.get_model("catalog", "Product")
    assert migrated_product.objects.get(pk=old_product.pk).is_published is True
