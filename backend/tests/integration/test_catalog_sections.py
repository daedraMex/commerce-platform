import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.catalog.models import Category, Product, ProductVariant, Section
from apps.stores.models import Store

pytestmark = pytest.mark.django_db


def make_store(slug="home", name=None):
    return Store.objects.create(slug=slug, name=name or slug.title())


def make_section(store, *, slug="kawaii", name="Kawaii", **extra):
    return Section.objects.create(store=store, slug=slug, name=name, **extra)


def make_category(
    store,
    section,
    *,
    slug="frazada",
    name="Frazada",
    sku_code="FRZ",
    option_schema=None,
    attribute_schema=None,
):
    return Category.objects.create(
        store=store,
        section=section,
        name=name,
        slug=slug,
        sku_code=sku_code,
        shape=Category.Shape.RECTANGLE,
        option_schema=option_schema or [],
        attribute_schema=attribute_schema or [],
    )


def test_a_section_defaults_its_identity_fields_and_has_no_whatsapp_number():
    home = make_store()
    section = Section.objects.create(store=home, name="Kawaii")

    assert section.slug == "kawaii"
    assert section.description == ""
    assert section.logo_url is None
    assert section.brand_colors == {}
    assert section.tiktok_url is None
    assert section.instagram_url is None
    assert section.is_active is True
    assert not any("whatsapp" in field.name for field in Section._meta.get_fields())


def test_section_slug_is_unique_per_store_and_normalized():
    home = make_store("home")
    anime = make_store("anime")
    make_section(home, slug="Kawaii Térmica", name="Kawaii")

    with pytest.raises(IntegrityError), transaction.atomic():
        make_section(home, slug="kawaii-termica", name="Other")

    assert make_section(anime, slug="kawaii-termica", name="Kawaii").pk is not None


@pytest.mark.parametrize("slug", ["p", "P", "p!", " P "])
def test_section_slug_may_never_be_the_product_route_segment(slug):
    home = make_store()

    with pytest.raises(ValidationError):
        make_section(home, slug=slug, name="Reserved")

    assert not Section.objects.exists()


def test_a_section_slug_containing_p_is_valid():
    home = make_store()

    section = make_section(home, slug="Pamika", name="Pamika")

    assert section.slug == "pamika"


def test_a_section_slug_and_store_never_change():
    home = make_store("home")
    anime = make_store("anime")
    section = make_section(home)

    section.slug = "renamed"
    with pytest.raises(ValidationError):
        section.save()

    section.refresh_from_db()
    section.store = anime
    with pytest.raises(ValidationError):
        section.save()


def test_a_section_is_deactivated_never_deleted():
    home = make_store()
    section = make_section(home)

    with pytest.raises(ValidationError):
        section.delete()

    section.is_active = False
    section.save()
    assert Section.objects.filter(pk=section.pk, is_active=False).exists()


@pytest.mark.parametrize(
    "field",
    ["logo_url", "tiktok_url", "instagram_url"],
)
@pytest.mark.parametrize(
    "url",
    ["http://example.com/a.png", "javascript:alert(1)", "/relative/path", "ftp://example.com/a"],
)
def test_section_urls_must_be_absolute_https_urls(field, url):
    home = make_store()

    with pytest.raises(ValidationError):
        make_section(home, **{field: url})


def test_section_accepts_https_urls_and_brand_colors():
    home = make_store()
    section = make_section(
        home,
        logo_url="https://media.example.com/kawaii.png",
        brand_colors={"primary": "#ff8fb1", "accent": "#fff0f5"},
        tiktok_url="https://www.tiktok.com/@kawaii",
        instagram_url="https://www.instagram.com/kawaii",
    )

    assert section.brand_colors == {"primary": "#ff8fb1", "accent": "#fff0f5"}


@pytest.mark.parametrize(
    "brand_colors",
    [
        [],
        {"primary": "#FF8FB1"},
        {"primary": "ff8fb1"},
        {"primary": "#fff"},
        {"": "#ff8fb1"},
        {1: "#ff8fb1"},
    ],
)
def test_section_rejects_invalid_brand_colors(brand_colors):
    home = make_store()

    with pytest.raises(ValidationError):
        make_section(home, brand_colors=brand_colors)


def test_a_category_requires_a_section_of_its_store():
    home = make_store("home")
    anime = make_store("anime")
    make_section(home)
    anime_section = make_section(anime)

    with pytest.raises(ValidationError):
        Category.objects.create(
            store=home,
            name="No section",
            sku_code="NOS",
            shape=Category.Shape.RECTANGLE,
        )

    with pytest.raises(ValidationError):
        make_category(home, anime_section)


def test_a_category_cannot_be_created_in_or_moved_to_an_inactive_section():
    home = make_store()
    active = make_section(home, slug="kawaii", name="Kawaii")
    inactive = make_section(home, slug="retired", name="Retired", is_active=False)

    with pytest.raises(ValidationError):
        make_category(home, inactive)

    category = make_category(home, active)
    category.section = inactive
    with pytest.raises(ValidationError):
        category.save()


def test_a_category_in_a_deactivated_section_can_still_be_edited():
    home = make_store()
    section = make_section(home)
    category = make_category(home, section)
    section.is_active = False
    section.save()

    category.name = "Frazada Nueva"
    category.save()

    category.refresh_from_db()
    assert category.name == "Frazada Nueva"


def test_moving_a_category_moves_its_products_without_duplication_or_new_skus():
    home = make_store()
    kawaii = make_section(home, slug="kawaii", name="Kawaii")
    kitsune = make_section(home, slug="kitsune", name="Kitsune")
    category = make_category(home, kawaii)
    product = Product.objects.create(store=home, category=category, name="Frazada")
    variant = ProductVariant.objects.create(
        product=product,
        sku="FRZ-00001-IND",
        option_values={},
        price="199.00",
        cost="80.00",
    )

    category.section = kitsune
    category.save()

    product.refresh_from_db()
    variant.refresh_from_db()
    assert product.category_id == category.id
    assert product.category.section == kitsune
    assert variant.sku == "FRZ-00001-IND"
    assert Product.objects.filter(store=home, name="Frazada").count() == 1


def test_category_sku_code_is_unique_across_the_store_even_when_inactive():
    home = make_store("home")
    anime = make_store("anime")
    home_section = make_section(home)
    anime_section = make_section(anime, slug="kawaii", name="Kawaii")
    first = make_category(home, home_section, slug="first", name="First", sku_code="FRZ")
    first.is_active = False
    first.save()

    with pytest.raises(ValidationError):
        make_category(home, home_section, slug="second", name="Second", sku_code="frz")

    assert make_category(anime, anime_section, sku_code="FRZ").pk is not None
    assert Category.objects.filter(store=home).count() == 1
