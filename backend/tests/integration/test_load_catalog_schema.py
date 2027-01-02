import json
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.catalog.models import Category, Design, Product, ProductVariant, Section, Supplier
from apps.stores.models import Store
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db


def make_store(slug="home", name=None, *, is_active=True):
    return Store.objects.create(slug=slug, name=name or slug.title(), is_active=is_active)


def size_schema(*codes):
    return [
        {
            "code": "size",
            "label": "Size",
            "values": [
                {"code": code, "label": code, "width_cm": 80, "height_cm": 80} for code in codes
            ],
        }
    ]


def attribute_schema(*, required=True):
    return [
        {
            "code": "material",
            "label": "Material",
            "type": "text",
            "choices": [],
            "required": required,
        }
    ]


def category(slug="frazada", name="Frazada", sku_code="FRZ", **overrides):
    data = {
        "slug": slug,
        "name": name,
        "section": "general",
        "sku_code": sku_code,
        "shape": "rectangle",
        "option_schema": size_schema("IND", "MAT"),
        "attribute_schema": attribute_schema(),
    }
    data.update(overrides)
    return data


def definition(*categories, suppliers=("Beka", "Por definir"), **overrides):
    data = {
        "version": 1,
        "sections": [{"slug": "general", "name": "General"}],
        "suppliers": list(suppliers),
        "categories": list(categories) or [category()],
    }
    data.update(overrides)
    return data


def write_definition(tmp_path, data, filename="catalog-definition.json"):
    path = tmp_path / filename
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def run_load(*args, **options):
    stdout = StringIO()
    call_command("load_catalog_schema", *args, stdout=stdout, **options)
    return stdout.getvalue()


def make_variant(store, category, *, option_values=None):
    supplier = Supplier.objects.create(store=store, name="Existing supplier")
    design = Design.objects.create(
        store=store,
        supplier=supplier,
        name="Existing design",
        supplier_design_name="EXISTING DESIGN",
    )
    product = Product.objects.create(
        store=store,
        category=category,
        design=design,
        attributes={"material": "Cotton"},
    )
    return ProductVariant.objects.create(
        product=product,
        option_values={"size": "IND"} if option_values is None else option_values,
        price=Decimal("199.00"),
        cost=Decimal("80.00"),
    )


def test_creates_the_categories_and_suppliers_from_the_file(tmp_path):
    make_store()
    path = write_definition(tmp_path, definition())

    output = run_load(store="home", file=str(path))

    frazada = Category.objects.get(store__slug="home", slug="frazada")
    assert frazada.name == "Frazada"
    assert frazada.sku_code == "FRZ"
    assert frazada.shape == Category.Shape.RECTANGLE
    assert frazada.option_schema == size_schema("IND", "MAT")
    assert frazada.attribute_schema == attribute_schema()
    assert set(Supplier.objects.values_list("name", flat=True)) == {"Beka", "Por definir"}
    assert "Categories created: 1" in output
    assert "Suppliers created: 2" in output


def test_rerunning_the_same_file_converges_without_duplicates_or_deletes(tmp_path):
    home = make_store()
    path = write_definition(tmp_path, definition())
    run_load(store="home", file=str(path))
    Category.objects.create(
        store=home,
        section=ensure_section(home),
        name="Kept",
        slug="kept",
        sku_code="KPT",
        shape=Category.Shape.RECTANGLE,
    )
    Supplier.objects.create(store=home, name="Kept supplier")

    output = run_load(store="home", file=str(path))

    assert Category.objects.filter(store=home).count() == 2
    assert Supplier.objects.filter(store=home).count() == 3
    assert Category.objects.filter(store=home, slug="frazada").count() == 1
    assert Supplier.objects.filter(store=home, name="Beka").count() == 1
    assert "Categories unchanged: 1" in output
    assert "Suppliers unchanged: 2" in output


def test_an_evolved_file_updates_rows_and_leaves_omitted_rows_alone(tmp_path):
    home = make_store()
    run_load(store="home", file=str(write_definition(tmp_path, definition())))
    Category.objects.create(
        store=home,
        section=ensure_section(home),
        name="Kept",
        slug="kept",
        sku_code="KPT",
        shape=Category.Shape.RECTANGLE,
    )
    Supplier.objects.create(store=home, name="Kept supplier")
    path = write_definition(
        tmp_path,
        definition(
            category(name="Frazadas", option_schema=size_schema("IND", "MAT", "MAX")),
            category(slug="almohada", name="Almohada", sku_code="ALM"),
        ),
    )

    output = run_load(store="home", file=str(path))

    frazada = Category.objects.get(store=home, slug="frazada")
    assert frazada.name == "Frazadas"
    assert frazada.option_schema == size_schema("IND", "MAT", "MAX")
    assert Category.objects.filter(store=home, slug="almohada").exists()
    assert Category.objects.filter(store=home, slug="kept").exists()
    assert Supplier.objects.filter(store=home, name="Kept supplier").exists()
    assert "Categories created: 1" in output
    assert "Categories updated: 1" in output


def test_the_placeholder_supplier_is_created_even_when_the_file_omits_it(tmp_path):
    home = make_store()
    path = write_definition(tmp_path, definition(suppliers=("Beka",)))

    run_load(store="home", file=str(path))

    assert Supplier.objects.filter(store=home, name="Por definir").exists()


def test_dry_run_shows_the_exact_diff_and_writes_nothing(tmp_path):
    home = make_store()
    path = write_definition(tmp_path, definition())

    output = run_load(store="home", file=str(path), dry_run=True)

    assert not Category.objects.exists()
    assert not Supplier.objects.exists()
    assert "Category 'frazada' (create)" in output
    assert "name: 'Frazada'" in output
    assert "Supplier 'Beka' (create)" in output
    assert "Supplier 'Por definir' (create)" in output
    assert "Dry run: nothing was written." in output

    run_load(store="home", file=str(path))
    updated = write_definition(
        tmp_path,
        definition(category(name="Frazadas", sku_code="FRZ")),
        filename="catalog-definition-v2.json",
    )
    output = run_load(store="home", file=str(updated), dry_run=True)

    assert "Category 'frazada' (update)" in output
    assert "name: 'Frazada' -> 'Frazadas'" in output
    assert Category.objects.get(store=home, slug="frazada").name == "Frazada"


def test_a_sku_code_used_by_a_variant_can_never_change(tmp_path):
    home = make_store()
    run_load(store="home", file=str(write_definition(tmp_path, definition())))
    frazada = Category.objects.get(store=home, slug="frazada")
    make_variant(home, frazada)
    path = write_definition(tmp_path, definition(category(sku_code="NEW")))

    with pytest.raises(CommandError, match="SKU code cannot change"):
        run_load(store="home", file=str(path))

    frazada.refresh_from_db()
    assert frazada.sku_code == "FRZ"


def test_changing_pieces_of_a_presentation_value_used_by_a_variant_is_rejected(tmp_path):
    home = make_store()
    keychain = category(
        slug="llavero",
        name="Llavero",
        sku_code="LDS",
        shape="contour",
        label_format="keychain_tag",
        option_schema=keychain_options(),
    )
    run_load(store="home", file=str(write_definition(tmp_path, definition(keychain))))
    llavero = Category.objects.get(store=home, slug="llavero")
    make_variant(
        home,
        llavero,
        option_values={"presentation": "DOC", "character": "TANJIRO"},
    )
    changed_options = keychain_options()
    changed_options[0]["values"][1] = {"code": "DOC", "label": "Dozen", "pieces": 6}
    path = write_definition(
        tmp_path,
        definition({**keychain, "option_schema": changed_options}),
        filename="changed.json",
    )

    with pytest.raises(CommandError, match="DOC"):
        run_load(store="home", file=str(path))

    llavero.refresh_from_db()
    assert llavero.option_schema == keychain_options()


def test_an_invalid_schema_is_rejected_clearly_and_nothing_is_written(tmp_path):
    make_store()
    broken = category(option_schema=[{"code": "size", "label": "Size", "values": []}])
    path = write_definition(tmp_path, definition(broken))

    with pytest.raises(CommandError, match="size"):
        run_load(store="home", file=str(path))

    assert not Category.objects.exists()
    assert not Supplier.objects.exists()


def test_a_later_invalid_row_rolls_back_the_earlier_updates(tmp_path):
    home = make_store()
    run_load(store="home", file=str(write_definition(tmp_path, definition())))
    frazada = Category.objects.get(store=home, slug="frazada")
    make_variant(home, frazada)
    path = write_definition(
        tmp_path,
        definition(
            category(name="Frazadas"),
            category(slug="almohada", name="Almohada", sku_code="ALM", option_schema="not a list"),
        ),
    )

    with pytest.raises(CommandError):
        run_load(store="home", file=str(path))

    frazada.refresh_from_db()
    assert frazada.name == "Frazada"
    assert not Category.objects.filter(store=home, slug="almohada").exists()


def test_a_file_naming_another_store_is_rejected(tmp_path):
    make_store()
    path = write_definition(tmp_path, definition(store="anime"))

    with pytest.raises(CommandError, match="anime"):
        run_load(store="home", file=str(path))

    assert not Category.objects.exists()


def test_a_bad_json_file_is_rejected_before_anything_is_written(tmp_path):
    make_store()
    path = tmp_path / "catalog-definition.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(CommandError, match="not valid JSON"):
        run_load(store="home", file=str(path))

    assert not Category.objects.exists()
    assert not Supplier.objects.exists()


def test_an_unknown_or_inactive_store_is_rejected(tmp_path):
    path = write_definition(tmp_path, definition())
    make_store(is_active=False)

    with pytest.raises(CommandError, match="inactive"):
        run_load(store="home", file=str(path))
    with pytest.raises(CommandError, match="No store"):
        run_load(store="missing", file=str(path))


def keychain_options():
    return [
        {
            "code": "presentation",
            "label": "Presentation",
            "values": [
                {"code": "PZA", "label": "Piece", "pieces": 1},
                {"code": "DOC", "label": "Dozen", "pieces": 12},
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
    ]


def test_the_definition_sets_label_format_and_defaults_to_standard(tmp_path):
    make_store()
    path = write_definition(
        tmp_path,
        definition(
            category(),
            category(
                slug="llavero",
                name="Llavero",
                sku_code="LDS",
                shape="contour",
                label_format="keychain_tag",
                option_schema=keychain_options(),
            ),
        ),
    )

    run_load(store="home", file=str(path))

    frazada = Category.objects.get(store__slug="home", slug="frazada")
    llavero = Category.objects.get(store__slug="home", slug="llavero")
    assert frazada.label_format == Category.LabelFormat.STANDARD_2X1
    assert llavero.label_format == Category.LabelFormat.KEYCHAIN_TAG


def test_an_invalid_label_format_rejects_the_whole_load(tmp_path):
    make_store()
    path = write_definition(tmp_path, definition(category(label_format="giant_label")))

    with pytest.raises(CommandError, match="label format"):
        run_load(store="home", file=str(path))

    assert not Category.objects.exists()
    assert not Supplier.objects.exists()


def test_an_invalid_presentation_schema_rejects_the_whole_load(tmp_path):
    make_store()
    broken = category(
        option_schema=[
            {
                "code": "presentation",
                "label": "Presentation",
                "values": [{"code": "MDC", "label": "Half dozen", "pieces": 0}],
            }
        ]
    )
    path = write_definition(tmp_path, definition(broken))

    with pytest.raises(CommandError, match="pieces"):
        run_load(store="home", file=str(path))

    assert not Category.objects.exists()
    assert not Supplier.objects.exists()


def test_loading_a_store_never_changes_another_stores_label_format(tmp_path):
    home = make_store()
    anime = make_store("anime", "Anime")
    anime_category = Category.objects.create(
        store=anime,
        section=ensure_section(anime),
        name="Llavero",
        slug="llavero",
        sku_code="LDS",
        shape=Category.Shape.CONTOUR,
        label_format=Category.LabelFormat.KEYCHAIN_TAG,
        option_schema=keychain_options(),
    )
    path = write_definition(tmp_path, definition())

    run_load(store="home", file=str(path))

    anime_category.refresh_from_db()
    assert anime_category.label_format == Category.LabelFormat.KEYCHAIN_TAG
    assert (
        Category.objects.get(store=home, slug="frazada").label_format
        == Category.LabelFormat.STANDARD_2X1
    )


def test_mix_in_two_options_rejects_the_whole_load_without_touching_another_store(tmp_path):
    home = make_store()
    anime = make_store("anime", "Anime")
    other = Category.objects.create(
        store=anime,
        section=ensure_section(anime),
        name="Frazada anime",
        slug="frazada",
        sku_code="FRZ",
        shape=Category.Shape.RECTANGLE,
        option_schema=size_schema("IND"),
    )
    broken = category(
        option_schema=[
            {
                "code": "presentation",
                "label": "Presentation",
                "values": [{"code": "DOC", "label": "Dozen", "pieces": 12}],
            },
            {
                "code": "character",
                "label": "Character",
                "values": [{"code": "MIX", "label": "Assorted"}],
            },
            {
                "code": "color",
                "label": "Color",
                "values": [{"code": "MIX", "label": "Assorted"}],
            },
        ]
    )
    path = write_definition(tmp_path, definition(broken))

    with pytest.raises(CommandError, match="MIX"):
        run_load(store="home", file=str(path))

    assert not Category.objects.filter(store=home).exists()
    assert not Supplier.objects.exists()
    other.refresh_from_db()
    assert other.option_schema == size_schema("IND")
    assert other.label_format == Category.LabelFormat.STANDARD_2X1


def test_the_definition_creates_and_updates_sections_and_assigns_categories(tmp_path):
    home = make_store()
    sections = [
        {
            "slug": "abrigadita",
            "name": "Abrigadita",
            "description": "Home and blankets.",
            "logo_url": "https://media.example.com/abrigadita.png",
            "brand_colors": {"primary": "#8b5e3c"},
            "tiktok_url": "https://www.tiktok.com/@abrigadita",
            "instagram_url": "https://www.instagram.com/abrigadita",
        },
        {"slug": "kawaii", "name": "Kawaii"},
    ]
    path = write_definition(
        tmp_path,
        definition(
            category(section="abrigadita"),
            sections=sections,
        ),
    )

    run_load(store="home", file=str(path))

    abrigadita = Section.objects.get(store=home, slug="abrigadita")
    assert abrigadita.description == "Home and blankets."
    assert abrigadita.logo_url == "https://media.example.com/abrigadita.png"
    assert abrigadita.brand_colors == {"primary": "#8b5e3c"}
    assert abrigadita.tiktok_url == "https://www.tiktok.com/@abrigadita"
    assert abrigadita.instagram_url == "https://www.instagram.com/abrigadita"
    assert abrigadita.is_active is True
    assert Category.objects.get(store=home, slug="frazada").section == abrigadita

    updated = write_definition(
        tmp_path,
        definition(
            category(section="kawaii"),
            sections=[
                {**sections[0], "description": "Updated."},
                sections[1],
            ],
        ),
        filename="updated.json",
    )
    output = run_load(store="home", file=str(updated))

    abrigadita.refresh_from_db()
    assert abrigadita.description == "Updated."
    assert Category.objects.get(store=home, slug="frazada").section.slug == "kawaii"
    assert "Section 'abrigadita' (update)" in output
    assert "section: 'abrigadita' -> 'kawaii'" in output


def test_dry_run_with_sections_writes_nothing_and_reports_section_counts(tmp_path):
    home = make_store()
    sections = [
        {"slug": "abrigadita", "name": "Abrigadita"},
        {"slug": "kawaii", "name": "Kawaii"},
    ]
    path = write_definition(tmp_path, definition(category(section="abrigadita"), sections=sections))

    output = run_load(store="home", file=str(path), dry_run=True)

    assert not Section.objects.exists()
    assert not Category.objects.exists()
    assert not Supplier.objects.exists()
    assert "Sections created: 2" in output
    assert "Sections updated: 0" in output
    assert "Sections unchanged: 0" in output
    assert "Section 'abrigadita' (create)" in output
    assert "Section 'kawaii' (create)" in output
    assert "Dry run: nothing was written." in output

    run_load(store="home", file=str(path))
    updated = write_definition(
        tmp_path,
        definition(
            category(section="abrigadita"),
            sections=[{"slug": "abrigadita", "name": "Abrigadita Home"}, sections[1]],
        ),
        filename="updated.json",
    )
    output = run_load(store="home", file=str(updated), dry_run=True)

    assert "Sections created: 0" in output
    assert "Sections updated: 1" in output
    assert "Sections unchanged: 1" in output
    assert "Section 'abrigadita' (update)" in output
    assert "Section 'kawaii' (unchanged)" in output
    assert "Dry run: nothing was written." in output
    assert Section.objects.get(store=home, slug="abrigadita").name == "Abrigadita"


def test_loading_the_same_definition_twice_reports_sections_and_categories_unchanged(tmp_path):
    make_store()
    sections = [
        {
            "slug": "abrigadita",
            "name": "Abrigadita",
            "description": "Home and blankets.",
            "logo_url": "https://media.example.com/abrigadita.png",
            "brand_colors": {"primary": "#8b5e3c"},
            "tiktok_url": "https://www.tiktok.com/@abrigadita",
            "instagram_url": "https://www.instagram.com/abrigadita",
        },
        {"slug": "kawaii", "name": "Kawaii"},
    ]
    path = write_definition(tmp_path, definition(category(section="abrigadita"), sections=sections))
    run_load(store="home", file=str(path))
    before_sections = list(Section.objects.order_by("pk").values())
    before_categories = list(Category.objects.order_by("pk").values())
    before_suppliers = list(Supplier.objects.order_by("pk").values())

    output = run_load(store="home", file=str(path))

    assert "Sections created: 0" in output
    assert "Sections updated: 0" in output
    assert "Sections unchanged: 2" in output
    assert "Categories created: 0" in output
    assert "Categories updated: 0" in output
    assert "Categories unchanged: 1" in output
    assert "Section 'abrigadita' (unchanged)" in output
    assert "Section 'kawaii' (unchanged)" in output
    assert "Category 'frazada' (unchanged)" in output
    assert list(Section.objects.order_by("pk").values()) == before_sections
    assert list(Category.objects.order_by("pk").values()) == before_categories
    assert list(Supplier.objects.order_by("pk").values()) == before_suppliers


def test_a_section_missing_from_the_file_is_neither_deleted_nor_deactivated(tmp_path):
    home = make_store()
    sections = [
        {"slug": "abrigadita", "name": "Abrigadita"},
        {"slug": "kawaii", "name": "Kawaii"},
    ]
    path = write_definition(
        tmp_path,
        definition(
            category(section="abrigadita"),
            category(slug="llavero", name="Llavero", sku_code="LDS", section="kawaii"),
            sections=sections,
        ),
    )
    run_load(store="home", file=str(path))
    kawaii = Section.objects.get(store=home, slug="kawaii")
    llavero = Category.objects.get(store=home, slug="llavero")

    evolved = write_definition(
        tmp_path,
        definition(
            category(section="abrigadita"),
            sections=[{"slug": "abrigadita", "name": "Abrigadita"}],
        ),
        filename="evolved.json",
    )
    output = run_load(store="home", file=str(evolved))

    kawaii.refresh_from_db()
    llavero.refresh_from_db()
    assert kawaii.is_active is True
    assert llavero.is_active is True
    assert llavero.section == kawaii
    assert Category.objects.filter(store=home, slug="llavero").exists()
    assert "Sections unchanged: 1" in output


def test_loading_a_store_never_reads_changes_or_reports_another_stores_sections(tmp_path):
    home = make_store()
    anime = make_store("anime", "Anime")
    anime_section = Section.objects.create(
        store=anime, slug="general", name="Anime General", description="Anime stuff."
    )
    anime_category = Category.objects.create(
        store=anime,
        section=anime_section,
        name="Frazada anime",
        slug="frazada",
        sku_code="FRZ",
        shape=Category.Shape.RECTANGLE,
        option_schema=size_schema("IND"),
    )
    path = write_definition(
        tmp_path,
        definition(
            category(section="general", name="Home Frazada"),
            sections=[{"slug": "general", "name": "Home General"}],
        ),
    )

    output = run_load(store="home", file=str(path))

    anime_section.refresh_from_db()
    anime_category.refresh_from_db()
    home_section = Section.objects.get(store=home, slug="general")
    assert home_section.pk != anime_section.pk
    assert home_section.name == "Home General"
    assert anime_section.name == "Anime General"
    assert anime_section.description == "Anime stuff."
    assert anime_category.name == "Frazada anime"
    assert anime_category.section == anime_section
    assert "Sections created: 1" in output
    assert "Sections updated: 0" in output


@pytest.mark.parametrize(
    "sections_or_category",
    [
        lambda: ([{"slug": "dup", "name": "One"}, {"slug": "dup", "name": "Two"}], category()),
        lambda: ([{"slug": "p", "name": "Reserved"}], category()),
        lambda: (
            [{"slug": "general", "name": "General", "logo_url": "http://example.com/a.png"}],
            category(),
        ),
        lambda: ([], category()),
        lambda: (
            [{"slug": "general", "name": "General", "is_active": False}],
            category(),
        ),
        lambda: ([{"slug": "other", "name": "Other"}], category()),
    ],
)
def test_invalid_sections_reject_the_whole_definition_before_writing(
    tmp_path, sections_or_category
):
    make_store()
    sections, configured_category = sections_or_category()
    path = write_definition(
        tmp_path,
        definition(configured_category, sections=sections),
    )

    with pytest.raises(CommandError):
        run_load(store="home", file=str(path))

    assert not Section.objects.exists()
    assert not Category.objects.exists()
    assert not Supplier.objects.exists()
