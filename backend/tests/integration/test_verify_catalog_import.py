import csv
import json
from decimal import Decimal
from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command

from apps.catalog.models import Category, Design, Product, ProductVariant, Section, Supplier
from apps.stores.models import Store
from tests.sections import ensure_section

pytestmark = pytest.mark.django_db

FIELDNAMES = [
    "category",
    "supplier",
    "supplier_design_name",
    "design_name",
    "option_values",
    "price",
    "compare_at_price",
    "cost",
    "weight_grams",
    "package_length_cm",
    "package_width_cm",
    "package_height_cm",
    "collections",
    "attributes",
    "description",
    "main_image",
    "gallery_images",
]


def definition_data(*extra_categories, suppliers=("Beka", "Por definir")):
    return {
        "version": 1,
        "sections": [{"slug": "general", "name": "General"}],
        "suppliers": list(suppliers),
        "categories": [
            {
                "slug": "frazada",
                "name": "Frazada",
                "section": "general",
                "sku_code": "FRZ",
                "shape": "rectangle",
                "option_schema": [
                    {
                        "code": "size",
                        "label": "Size",
                        "values": [
                            {
                                "code": "IND",
                                "label": "Individual",
                                "width_cm": 150,
                                "height_cm": 200,
                            },
                            {
                                "code": "MAT",
                                "label": "Matrimonial",
                                "width_cm": 195,
                                "height_cm": 220,
                            },
                        ],
                    }
                ],
                "attribute_schema": [
                    {
                        "code": "material",
                        "label": "Material",
                        "type": "text",
                        "choices": [],
                        "required": True,
                    }
                ],
            },
            *extra_categories,
        ],
    }


def extra_category(slug="almohada", name="Almohada", sku_code="ALM"):
    return {
        "slug": slug,
        "name": name,
        "section": "general",
        "sku_code": sku_code,
        "shape": "rectangle",
        "option_schema": [],
        "attribute_schema": [],
    }


def row(**overrides):
    values = {
        "category": "frazada",
        "supplier": "Beka",
        "supplier_design_name": "JACK TODOS",
        "design_name": "Jack Todos",
        "option_values": "size=IND",
        "price": "199.00",
        "compare_at_price": "",
        "cost": "80.00",
        "weight_grams": "",
        "package_length_cm": "",
        "package_width_cm": "",
        "package_height_cm": "",
        "collections": "",
        "attributes": "material=Flannel premier",
        "description": "",
        "main_image": "",
        "gallery_images": "",
    }
    values.update(overrides)
    return values


def default_rows():
    return [
        row(option_values="size=IND"),
        row(option_values="size=MAT"),
        row(
            supplier_design_name="DONA AZUL",
            design_name="Dona Azul",
            option_values="size=IND",
        ),
    ]


def write_definition(tmp_path, data, filename="home.definition.json"):
    path = tmp_path / filename
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def write_csv(tmp_path, rows, filename="home.csv"):
    path = tmp_path / filename
    with path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_manifest(tmp_path, entries, filename="manifest.json"):
    path = tmp_path / filename
    path.write_text(json.dumps({"version": 1, "stores": entries}), encoding="utf-8")
    return path


def manifest_entry(definition_path, rows_path, *, slug="home", **overrides):
    entry = {
        "slug": slug,
        "definition": str(definition_path),
        "rows": str(rows_path),
    }
    entry.update(overrides)
    return entry


def import_home(tmp_path, *, rows=None, definition=None):
    store = Store.objects.create(slug="home", name="Home")
    operator = get_user_model().objects.create_user(
        email="operator@example.com",
        password="s3cret-pass",
        is_active=True,
        is_superuser=True,
        is_staff=True,
    )
    definition_path = write_definition(tmp_path, definition or definition_data())
    rows_path = write_csv(tmp_path, rows or default_rows())
    call_command("load_catalog_schema", store="home", file=str(definition_path))
    call_command(
        "import_catalog",
        store="home",
        csv=str(rows_path),
        operator=operator.email,
    )
    manifest = write_manifest(tmp_path, [manifest_entry(definition_path, rows_path)])
    return store, operator, definition_path, rows_path, manifest


def invoke_verify(manifest, **options):
    stdout = StringIO()
    error = None
    try:
        call_command("verify_catalog_import", manifest=str(manifest), stdout=stdout, **options)
    except CommandError as exc:
        error = exc
    return stdout.getvalue(), error


def verify_fails(manifest, **options):
    output, error = invoke_verify(manifest, **options)
    assert error is not None
    return output


def verify_passes(manifest, **options):
    output, error = invoke_verify(manifest, **options)
    assert error is None, output
    return output


def test_a_clean_import_matches_its_sheets_and_writes_nothing(tmp_path):
    store, _operator, _definition, _rows, manifest = import_home(tmp_path)
    before = list(
        ProductVariant.objects.order_by("pk").values_list(
            "sku", "price", "compare_at_price", "cost", "option_values", "is_active"
        )
    )

    output = verify_passes(manifest)

    assert "Stores checked: 1" in output
    assert "Mismatches: 0" in output
    assert "Catalog import matches its sheets." in output
    after = list(
        ProductVariant.objects.order_by("pk").values_list(
            "sku", "price", "compare_at_price", "cost", "option_values", "is_active"
        )
    )
    assert after == before
    assert Store.objects.get(pk=store.pk).is_active is True


def test_a_missing_store_is_reported(tmp_path):
    definition = write_definition(tmp_path, definition_data(), filename="anime.definition.json")
    rows = write_csv(tmp_path, default_rows(), filename="anime.csv")
    manifest = write_manifest(
        tmp_path, [manifest_entry(definition, rows, slug="anime")], filename="anime-manifest.json"
    )

    output = verify_fails(manifest)

    assert "Missing store 'anime'" in output


def test_an_inactive_store_is_a_changed_store(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    Store.objects.filter(pk=store.pk).update(is_active=False)

    output = verify_fails(manifest)

    assert "Store 'home' has is_active false, expected true" in output


def test_a_missing_category_is_reported(tmp_path):
    _store, _operator, _definition_path, _rows_path, _manifest = import_home(tmp_path)
    definition = write_definition(
        tmp_path, definition_data(extra_category()), filename="evolved.definition.json"
    )
    manifest = write_manifest(
        tmp_path,
        [manifest_entry(definition, tmp_path / "home.csv")],
        filename="evolved-manifest.json",
    )

    output = verify_fails(manifest)

    assert "Missing category 'almohada'" in output


def test_an_unexpected_category_is_reported_and_ignore_extra_skips_it(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    Category.objects.create(
        store=store,
        section=ensure_section(store),
        slug="almohada",
        name="Almohada",
        sku_code="ALM",
        shape=Category.Shape.RECTANGLE,
    )

    output = verify_fails(manifest)
    assert "Unexpected category 'almohada'" in output

    output = verify_passes(manifest, ignore_extra=True)
    assert "Mismatches: 0" in output


def test_a_changed_category_is_reported(tmp_path):
    _store, _operator, _definition_path, _rows_path, manifest = import_home(tmp_path)
    Category.objects.filter(slug="frazada").update(name="Frazadas")

    output = verify_fails(manifest)

    assert 'Changed category \'frazada\': name is "Frazadas", expected "Frazada"' in output


def test_a_missing_supplier_is_reported(tmp_path):
    _store, _operator, _definition_path, _rows_path, _manifest = import_home(tmp_path)
    definition = write_definition(
        tmp_path,
        definition_data(suppliers=("Beka", "Por definir", "Nueva")),
        filename="evolved.definition.json",
    )
    manifest = write_manifest(
        tmp_path,
        [manifest_entry(definition, tmp_path / "home.csv")],
        filename="evolved-manifest.json",
    )

    output = verify_fails(manifest)

    assert "Missing supplier 'Nueva'" in output


def test_an_unexpected_supplier_is_reported_and_ignore_extra_skips_it(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    Supplier.objects.create(store=store, name="Nueva")

    output = verify_fails(manifest)
    assert "Unexpected supplier 'Nueva'" in output

    assert "Mismatches: 0" in verify_passes(manifest, ignore_extra=True)


def test_a_changed_supplier_is_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    Supplier.objects.filter(store=store, name="Beka").update(is_active=False)

    output = verify_fails(manifest)

    assert "Changed supplier 'Beka': is_active is false, expected true" in output


def test_a_missing_design_is_reported(tmp_path):
    _store, _operator, _definition_path, _rows_path, _manifest = import_home(tmp_path)
    rows = write_csv(
        tmp_path,
        [*default_rows(), row(supplier_design_name="NEW ONE", design_name="New One")],
        filename="evolved.csv",
    )
    manifest = write_manifest(
        tmp_path,
        [manifest_entry(tmp_path / "home.definition.json", rows)],
        filename="evolved-manifest.json",
    )

    output = verify_fails(manifest)

    assert "Missing design 'Beka / NEW ONE'" in output


def test_an_unexpected_design_is_reported_and_ignore_extra_skips_it(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    supplier = Supplier.objects.get(store=store, name="Beka")
    Design.objects.create(
        store=store,
        supplier=supplier,
        name="Extra",
        supplier_design_name="EXTRA",
    )

    output = verify_fails(manifest)
    assert "Unexpected design 'Beka / EXTRA'" in output

    assert "Mismatches: 0" in verify_passes(manifest, ignore_extra=True)


def test_a_changed_design_is_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    Design.objects.filter(store=store, supplier_design_name="JACK TODOS").update(name="Other")

    output = verify_fails(manifest)

    assert 'Changed design \'Beka / JACK TODOS\': name is "Other", expected "Jack Todos"' in output


def test_a_missing_product_is_reported(tmp_path):
    _store, _operator, _definition_path, _rows_path, _manifest = import_home(tmp_path)
    definition = write_definition(
        tmp_path, definition_data(extra_category()), filename="evolved.definition.json"
    )
    rows = write_csv(
        tmp_path,
        [
            *default_rows(),
            row(category="almohada", option_values="", attributes=""),
        ],
        filename="evolved.csv",
    )
    manifest = write_manifest(
        tmp_path,
        [manifest_entry(definition, rows)],
        filename="evolved-manifest.json",
    )

    output = verify_fails(manifest)

    assert "Missing product 'Beka / JACK TODOS / almohada'" in output


def test_an_unexpected_product_is_reported_and_ignore_extra_skips_it(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    category = Category.objects.get(store=store, slug="frazada")
    Product.objects.create(
        store=store,
        category=category,
        name="Manual",
        slug="manual",
        attributes={"material": "Cotton"},
    )

    output = verify_fails(manifest)
    assert "Unexpected product 'Manual'" in output

    assert "Mismatches: 0" in verify_passes(manifest, ignore_extra=True)


def test_changed_product_attributes_are_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    Product.objects.filter(store=store, name="Frazada Jack Todos").update(
        attributes={"material": "Other"}
    )

    output = verify_fails(manifest)

    assert "Changed product 'Beka / JACK TODOS / frazada': attributes" in output


def test_changed_variant_prices_are_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    ProductVariant.objects.filter(store=store, sku="FRZ-00001-IND").update(
        price=Decimal("189.00"),
        cost=Decimal("70.00"),
        compare_at_price=Decimal("250.00"),
    )

    output = verify_fails(manifest)

    assert 'Changed variant \'FRZ-00001-IND\': price is "189.00", expected "199.00"' in output
    assert 'Changed variant \'FRZ-00001-IND\': cost is "70.00", expected "80.00"' in output
    assert 'compare_at_price is "250.00", expected null' in output


def test_a_missing_variant_and_sku_are_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    ProductVariant.objects.filter(store=store, sku="FRZ-00001-IND").delete()

    output = verify_fails(manifest)

    assert "Missing variant 'FRZ-00001-IND'" in output
    assert "Missing SKU 'FRZ-00001-IND'" in output


def test_an_unexpected_variant_and_sku_are_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    supplier = Supplier.objects.get(store=store, name="Beka")
    category = Category.objects.get(store=store, slug="frazada")
    design = Design.objects.create(
        store=store,
        supplier=supplier,
        name="Extra",
        supplier_design_name="EXTRA",
    )
    product = Product.objects.create(
        store=store,
        category=category,
        design=design,
        attributes={"material": "Cotton"},
    )
    ProductVariant.objects.create(
        product=product,
        option_values={"size": "IND"},
        price=Decimal("199.00"),
        cost=Decimal("80.00"),
    )

    output = verify_fails(manifest)
    assert "Unexpected variant 'Frazada Extra'" in output
    assert "Unexpected SKU 'FRZ-00003-IND'" in output

    assert "Mismatches: 0" in verify_passes(manifest, ignore_extra=True)


def test_changed_variant_option_values_are_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    ProductVariant.objects.filter(store=store, sku="FRZ-00001-IND").update(
        option_values={"size": "XXX"}
    )

    output = verify_fails(manifest)

    assert "Changed variant 'FRZ-00001-IND': option_values" in output


def test_a_changed_sku_is_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    ProductVariant.objects.filter(store=store, sku="FRZ-00001-IND").update(sku="FRZ-99999-IND")

    output = verify_fails(manifest)

    assert (
        'Changed sku \'FRZ-00001-IND\': sku is "FRZ-99999-IND", expected "FRZ-00001-IND"' in output
    )


def test_a_duplicate_sku_in_the_sheets_is_reported(tmp_path):
    _store, _operator, _definition_path, _rows_path, _manifest = import_home(tmp_path)
    rows = write_csv(
        tmp_path,
        [*default_rows(), row(option_values="size=IND")],
        filename="duplicated.csv",
    )
    manifest = write_manifest(
        tmp_path,
        [manifest_entry(tmp_path / "home.definition.json", rows)],
        filename="duplicated-manifest.json",
    )

    output = verify_fails(manifest)

    assert "Duplicate row for Beka / JACK TODOS / frazada" in output
    assert "Duplicate SKU 'FRZ-00001-IND' in the sheets" in output


def test_a_sku_colliding_with_another_product_is_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    ProductVariant.objects.filter(store=store, sku="FRZ-00001-IND").delete()
    ProductVariant.objects.filter(store=store, sku="FRZ-00002-IND").update(sku="FRZ-00001-IND")

    output = verify_fails(manifest)

    assert "SKU 'FRZ-00001-IND' belongs to another product ('Frazada Dona Azul')" in output


def test_json_output_is_a_machine_readable_artifact(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    Product.objects.filter(store=store, name="Frazada Jack Todos").update(
        attributes={"material": "Other"}
    )

    output = verify_fails(manifest, as_json=True)
    artifact = json.loads(output)

    assert artifact["ok"] is False
    assert artifact["stores_checked"] == 1
    assert artifact["mismatch_count"] == len(artifact["mismatches"])
    mismatch = artifact["mismatches"][0]
    assert mismatch["store"] == "home"
    assert mismatch["entity"] == "product"
    assert mismatch["kind"] == "changed"
    assert mismatch["field"] == "attributes"
    assert mismatch["expected"] == {"material": "Flannel premier"}
    assert mismatch["actual"] == {"material": "Other"}


def test_json_output_is_clean_when_the_catalog_matches(tmp_path):
    _store, _operator, _definition_path, _rows_path, manifest = import_home(tmp_path)

    artifact = json.loads(verify_passes(manifest, as_json=True))

    assert artifact == {
        "version": 1,
        "ok": True,
        "stores_checked": 1,
        "mismatch_count": 0,
        "mismatches": [],
    }


def test_manifest_paths_are_relative_to_the_manifest_file(tmp_path):
    store, operator, definition_path, rows_path, _manifest = import_home(tmp_path)
    nested = tmp_path / "stores"
    nested.mkdir()
    definition_path.rename(nested / "home.definition.json")
    rows_path.rename(nested / "home.csv")
    manifest = write_manifest(
        tmp_path,
        [
            {
                "slug": "home",
                "definition": "stores/home.definition.json",
                "rows": "stores/home.csv",
            }
        ],
        filename="relative-manifest.json",
    )

    output = verify_passes(manifest)

    assert "Mismatches: 0" in output


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"version": 2, "stores": []}, "Unsupported catalog manifest version 2"),
        ({"version": 1}, "missing the 'stores' list"),
        ({"stores": [{"slug": "home"}]}, "needs a non-empty 'definition' path"),
        (
            {
                "stores": [
                    {
                        "slug": "home",
                        "definition": "definition.json",
                        "rows": "rows.csv",
                    },
                    {
                        "slug": "home",
                        "definition": "definition.json",
                        "rows": "rows.csv",
                    },
                ]
            },
            "listed twice",
        ),
    ],
)
def test_an_invalid_manifest_fails_before_comparing(tmp_path, data, message):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(CommandError, match=message):
        call_command("verify_catalog_import", manifest=str(manifest), stdout=StringIO())

    assert not Store.objects.exists()


def test_an_unexpected_section_is_reported_and_ignore_extra_skips_it(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    Section.objects.create(store=store, slug="extra", name="Extra")

    output = verify_fails(manifest)
    assert "Unexpected section 'extra'" in output

    assert "Mismatches: 0" in verify_passes(manifest, ignore_extra=True)


def test_a_changed_category_section_is_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    other = Section.objects.create(store=store, slug="other", name="Other")
    Category.objects.filter(store=store, slug="frazada").update(section=other)

    output = verify_fails(manifest)

    assert 'Changed category \'frazada\': section is "other", expected "general"' in output


def test_a_missing_section_is_reported(tmp_path):
    store, *_rest, manifest = import_home(tmp_path)
    Section.objects.filter(store=store, slug="general").update(name="Changed")

    output = verify_fails(manifest)

    assert 'Changed section \'general\': name is "Changed", expected "General"' in output


def test_verifying_a_store_never_reads_or_reports_another_stores_same_slug_sections(tmp_path):
    home, *_rest, manifest = import_home(tmp_path)
    anime = Store.objects.create(slug="anime", name="Anime")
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
        option_schema=[],
    )
    anime_before = Section.objects.filter(pk=anime_section.pk).values().get()
    anime_category_before = Category.objects.filter(pk=anime_category.pk).values().get()

    output = verify_passes(manifest)

    assert "Mismatches: 0" in output
    assert "Anime General" not in output
    assert "Frazada anime" not in output
    assert Section.objects.filter(pk=anime_section.pk).values().get() == anime_before
    assert Category.objects.filter(pk=anime_category.pk).values().get() == anime_category_before

    Section.objects.filter(store=home, slug="general").update(name="Home Changed")
    output = verify_fails(manifest)

    assert 'Changed section \'general\': name is "Home Changed", expected "General"' in output
    assert "Mismatches: 1" in output
    assert "Anime General" not in output
