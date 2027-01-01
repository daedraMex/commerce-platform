"""Read-only verification that imported catalogs match the operator's sheets.

The manifest lists the stores of an initial load, each with its catalog
definition and its one-row-per-variant CSV. Verification parses those files with
the same rules as ``load_catalog_schema`` and ``import_catalog`` and compares the
result with the database without writing anything.
"""

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from apps.catalog.management.definition import load_catalog_definition
from apps.catalog.management.support import read_catalog_rows
from apps.catalog.models import Category, Design, Product, ProductVariant, Section, Supplier
from apps.catalog.rules import build_sku, default_product_name, normalize_sku
from apps.stores.services import get_store_by_slug

MANIFEST_VERSION = 1

STORE_ENTITY = "store"
SECTION_ENTITY = "section"
CATEGORY_ENTITY = "category"
SUPPLIER_ENTITY = "supplier"
DESIGN_ENTITY = "design"
PRODUCT_ENTITY = "product"
VARIANT_ENTITY = "variant"
SKU_ENTITY = "sku"
ROW_ENTITY = "row"

MISSING = "missing"
UNEXPECTED = "unexpected"
CHANGED = "changed"
DUPLICATE = "duplicate"
COLLISION = "collision"
INVALID = "invalid"

VARIANT_FIELDS = (
    "price",
    "compare_at_price",
    "cost",
    "weight_grams",
    "package_length_cm",
    "package_width_cm",
    "package_height_cm",
)


class ManifestError(ValueError):
    """The catalog import manifest cannot be read or is malformed."""


@dataclass(frozen=True)
class ManifestStore:
    slug: str
    definition_path: Path
    rows_path: Path
    active: bool = True


@dataclass(frozen=True)
class Manifest:
    path: Path
    stores: tuple[ManifestStore, ...]


@dataclass(frozen=True)
class Mismatch:
    store: str
    entity: str
    identity: str
    kind: str
    message: str
    field: str | None = None
    expected: object = None
    actual: object = None

    def as_dict(self):
        return {
            "store": self.store,
            "entity": self.entity,
            "identity": self.identity,
            "kind": self.kind,
            "field": self.field,
            "expected": _json_value(self.expected),
            "actual": _json_value(self.actual),
            "message": self.message,
        }


@dataclass
class VerificationReport:
    stores_checked: int
    mismatches: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.mismatches

    def as_dict(self):
        return {
            "version": MANIFEST_VERSION,
            "ok": self.ok,
            "stores_checked": self.stores_checked,
            "mismatch_count": len(self.mismatches),
            "mismatches": [mismatch.as_dict() for mismatch in self.mismatches],
        }

    def render(self):
        lines = []
        by_store = defaultdict(list)
        for mismatch in self.mismatches:
            by_store[mismatch.store].append(mismatch)

        for store_slug in sorted(by_store):
            lines.append(f"Store '{store_slug}':")
            for mismatch in by_store[store_slug]:
                lines.append(f"  [{mismatch.entity}] {mismatch.message}")
            lines.append("")

        lines.append(f"Stores checked: {self.stores_checked}")
        lines.append(f"Mismatches: {len(self.mismatches)}")
        if self.ok:
            lines.append("Catalog import matches its sheets.")
        return "\n".join(lines) + "\n"


def load_manifest(path):
    """Read a catalog manifest and resolve its file paths relative to the manifest."""
    manifest_path = Path(path).expanduser()
    try:
        text = manifest_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ManifestError(
            f"The catalog manifest {path!r} is not valid UTF-8: {error}."
        ) from error
    except OSError as error:
        raise ManifestError(f"Cannot read the catalog manifest {path!r}: {error}.") from error

    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ManifestError(
            f"The catalog manifest {path!r} is not valid JSON: "
            f"{error.msg} at line {error.lineno}, column {error.colno}."
        ) from error

    return parse_manifest(data, base_path=manifest_path.parent, source=path)


def parse_manifest(data, *, base_path, source="<manifest>"):
    """Validate a catalog manifest object and normalize its stores."""
    if isinstance(data, list):
        entries = data
        version = MANIFEST_VERSION
    elif isinstance(data, dict):
        version = data.get("version", MANIFEST_VERSION)
        if isinstance(version, bool) or version != MANIFEST_VERSION:
            raise ManifestError(
                f"Unsupported catalog manifest version {version!r}; "
                f"this command supports version {MANIFEST_VERSION}."
            )
        if "stores" not in data:
            raise ManifestError("The catalog manifest is missing the 'stores' list.")
        entries = data["stores"]
    else:
        raise ManifestError("The catalog manifest must be a JSON object.")

    if isinstance(entries, dict):
        entries = _stores_from_mapping(entries)
    if not isinstance(entries, list):
        raise ManifestError("The catalog manifest's 'stores' must be a list or an object.")

    stores = []
    seen_slugs = set()
    for index, entry in enumerate(entries, start=1):
        store = _parse_store(index, entry, base_path)
        if store.slug in seen_slugs:
            raise ManifestError(f"Store {store.slug!r} is listed twice in the manifest.")
        seen_slugs.add(store.slug)
        stores.append(store)

    return Manifest(path=Path(source), stores=tuple(stores))


def _stores_from_mapping(entries):
    stores = []
    for index, (slug, entry) in enumerate(entries.items(), start=1):
        if not isinstance(entry, dict):
            raise ManifestError(f"Store {index} must be a JSON object.")
        entry = dict(entry)
        entry.setdefault("slug", slug)
        stores.append(entry)
    return stores


def _parse_store(index, entry, base_path):
    if not isinstance(entry, dict):
        raise ManifestError(f"Store {index} must be a JSON object.")

    slug = _first(entry, ("slug", "store"))
    if not isinstance(slug, str) or not slug.strip():
        raise ManifestError(f"Store {index} needs a non-empty 'slug'.")
    slug = slug.strip()

    active = _first(entry, ("active", "is_active"), default=True)
    if not isinstance(active, bool):
        raise ManifestError(f"Store {slug!r} needs a boolean 'active'.")

    definition = _first(entry, ("definition", "catalog_definition", "schema"))
    if not isinstance(definition, str) or not definition.strip():
        raise ManifestError(f"Store {slug!r} needs a non-empty 'definition' path.")

    rows = _first(entry, ("rows", "csv", "rows_csv"))
    if not isinstance(rows, str) or not rows.strip():
        raise ManifestError(f"Store {slug!r} needs a non-empty 'rows' path.")

    return ManifestStore(
        slug=slug,
        definition_path=_resolve_path(base_path, definition),
        rows_path=_resolve_path(base_path, rows),
        active=active,
    )


def _first(entry, keys, default=None):
    for key in keys:
        if key in entry and entry[key] is not None:
            return entry[key]
    return default


def _resolve_path(base_path, value):
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    return base_path / path


def verify_catalog_import(manifest, *, ignore_extra=False):
    """Compare every manifest store with the imported catalog, writing nothing."""
    mismatches = []
    for entry in manifest.stores:
        _verify_store(entry, mismatches, ignore_extra=ignore_extra)
    return VerificationReport(stores_checked=len(manifest.stores), mismatches=mismatches)


def _verify_store(entry, mismatches, *, ignore_extra):
    definition = load_catalog_definition(entry.definition_path, store_slug=entry.slug)
    rows, rejections = read_catalog_rows(
        entry.rows_path,
        _definition_categories(definition),
        _definition_suppliers(definition),
    )

    for rejection in rejections:
        mismatches.append(
            Mismatch(
                store=entry.slug,
                entity=ROW_ENTITY,
                identity=f"line {rejection.line}",
                kind=INVALID,
                message=f"Row {rejection.line}: {rejection.reason}",
            )
        )

    store = get_store_by_slug(entry.slug)
    if store is None:
        mismatches.append(
            Mismatch(
                store=entry.slug,
                entity=STORE_ENTITY,
                identity=entry.slug,
                kind=MISSING,
                message=f"Missing store '{entry.slug}'.",
            )
        )
        return

    if store.is_active != entry.active:
        mismatches.append(
            Mismatch(
                store=entry.slug,
                entity=STORE_ENTITY,
                identity=entry.slug,
                kind=CHANGED,
                field="is_active",
                expected=entry.active,
                actual=store.is_active,
                message=(
                    f"Store '{entry.slug}' has is_active {_show(store.is_active)}, "
                    f"expected {_show(entry.active)}."
                ),
            )
        )

    actual_designs = _check_designs(entry, rows, mismatches, ignore_extra=ignore_extra)
    _check_sections(entry, definition, store, mismatches, ignore_extra=ignore_extra)
    _check_categories(entry, definition, store, mismatches, ignore_extra=ignore_extra)
    _check_suppliers(entry, definition, store, mismatches, ignore_extra=ignore_extra)
    actual_products = _check_products(
        entry, rows, actual_designs, store, mismatches, ignore_extra=ignore_extra
    )
    _check_variants(
        entry,
        rows,
        actual_designs,
        actual_products,
        store,
        mismatches,
        ignore_extra=ignore_extra,
    )


def _definition_categories(definition):
    return {
        category.slug: Category(
            slug=category.slug,
            name=category.name,
            sku_code=category.sku_code,
            shape=category.shape,
            label_format=category.label_format,
            option_schema=category.option_schema,
            attribute_schema=category.attribute_schema,
        )
        for category in definition.categories
    }


def _definition_suppliers(definition):
    return {name: Supplier(name=name) for name in definition.suppliers}


def _check_sections(entry, definition, store, mismatches, *, ignore_extra):
    actual = {section.slug: section for section in Section.objects.filter(store=store)}
    expected = {section.slug: section for section in definition.sections}

    for slug, section in expected.items():
        stored = actual.get(slug)
        if stored is None:
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=SECTION_ENTITY,
                    identity=slug,
                    kind=MISSING,
                    message=f"Missing section '{slug}'.",
                )
            )
            continue
        for field_name, value in section.values().items():
            _compare_field(entry, SECTION_ENTITY, slug, stored, field_name, value, mismatches)

    if ignore_extra:
        return
    for slug in sorted(set(actual) - set(expected)):
        mismatches.append(
            Mismatch(
                store=entry.slug,
                entity=SECTION_ENTITY,
                identity=slug,
                kind=UNEXPECTED,
                message=f"Unexpected section '{slug}'.",
            )
        )


def _check_categories(entry, definition, store, mismatches, *, ignore_extra):
    actual = {
        category.slug: category
        for category in Category.objects.filter(store=store).select_related("section")
    }
    expected = {category.slug: category for category in definition.categories}

    for slug, category in expected.items():
        stored = actual.get(slug)
        if stored is None:
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=CATEGORY_ENTITY,
                    identity=slug,
                    kind=MISSING,
                    message=f"Missing category '{slug}'.",
                )
            )
            continue
        for field_name, value in category.values().items():
            if field_name == "section":
                _compare_values(
                    entry,
                    CATEGORY_ENTITY,
                    slug,
                    "section",
                    stored.section.slug,
                    value,
                    mismatches,
                )
            else:
                _compare_field(entry, CATEGORY_ENTITY, slug, stored, field_name, value, mismatches)
        _compare_field(entry, CATEGORY_ENTITY, slug, stored, "is_active", True, mismatches)

    if ignore_extra:
        return
    for slug in sorted(set(actual) - set(expected)):
        mismatches.append(
            Mismatch(
                store=entry.slug,
                entity=CATEGORY_ENTITY,
                identity=slug,
                kind=UNEXPECTED,
                message=f"Unexpected category '{slug}'.",
            )
        )


def _check_suppliers(entry, definition, store, mismatches, *, ignore_extra):
    actual = {supplier.name: supplier for supplier in Supplier.objects.filter(store=store)}
    expected = set(definition.suppliers)

    for name in definition.suppliers:
        stored = actual.get(name)
        if stored is None:
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=SUPPLIER_ENTITY,
                    identity=name,
                    kind=MISSING,
                    message=f"Missing supplier '{name}'.",
                )
            )
            continue
        _compare_field(entry, SUPPLIER_ENTITY, name, stored, "is_active", True, mismatches)

    if ignore_extra:
        return
    for name in sorted(set(actual) - expected):
        mismatches.append(
            Mismatch(
                store=entry.slug,
                entity=SUPPLIER_ENTITY,
                identity=name,
                kind=UNEXPECTED,
                message=f"Unexpected supplier '{name}'.",
            )
        )


def _check_designs(entry, rows, mismatches, *, ignore_extra):
    actual = {
        _design_key(design.supplier.name, design.supplier_design_name): design
        for design in Design.objects.filter(store__slug=entry.slug).select_related("supplier")
    }
    expected = {}
    for row in rows:
        key = _design_key(row.supplier.name, row.supplier_design_name)
        expected.setdefault(key, row)

    for key, row in expected.items():
        identity = _design_identity(row.supplier.name, row.supplier_design_name)
        stored = actual.get(key)
        if stored is None:
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=DESIGN_ENTITY,
                    identity=identity,
                    kind=MISSING,
                    message=f"Missing design '{identity}'.",
                )
            )
            continue
        _compare_field(entry, DESIGN_ENTITY, identity, stored, "name", row.design_name, mismatches)
        _compare_field(entry, DESIGN_ENTITY, identity, stored, "is_active", True, mismatches)

    if not ignore_extra:
        for key in sorted(set(actual) - set(expected)):
            design = actual[key]
            identity = _design_identity(design.supplier.name, design.supplier_design_name)
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=DESIGN_ENTITY,
                    identity=identity,
                    kind=UNEXPECTED,
                    message=f"Unexpected design '{identity}'.",
                )
            )

    return actual


def _check_products(entry, rows, actual_designs, store, mismatches, *, ignore_extra):
    actual = {}
    for product in (
        Product.objects.filter(store=store)
        .select_related("category", "design", "design__supplier")
        .order_by("pk")
    ):
        if product.design_id is None:
            if not ignore_extra:
                mismatches.append(
                    Mismatch(
                        store=entry.slug,
                        entity=PRODUCT_ENTITY,
                        identity=product.slug,
                        kind=UNEXPECTED,
                        message=f"Unexpected product '{product.name}' without a design.",
                    )
                )
            continue
        key = (
            _design_key(product.design.supplier.name, product.design.supplier_design_name),
            product.category.slug,
        )
        actual[key] = product

    expected = {}
    for row in rows:
        key = (_design_key(row.supplier.name, row.supplier_design_name), row.category.slug)
        expected.setdefault(key, row)

    for key, row in expected.items():
        identity = _product_identity(row)
        stored = actual.get(key)
        if stored is None:
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=PRODUCT_ENTITY,
                    identity=identity,
                    kind=MISSING,
                    message=f"Missing product '{identity}'.",
                )
            )
            continue
        name = default_product_name(row.category.name, row.design_name)
        _compare_field(entry, PRODUCT_ENTITY, identity, stored, "name", name, mismatches)
        _compare_field(
            entry, PRODUCT_ENTITY, identity, stored, "attributes", row.attributes, mismatches
        )
        _compare_field(
            entry, PRODUCT_ENTITY, identity, stored, "description", row.description, mismatches
        )
        _compare_field(entry, PRODUCT_ENTITY, identity, stored, "is_active", True, mismatches)

    if not ignore_extra:
        for key in sorted(set(actual) - set(expected), key=str):
            product = actual[key]
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=PRODUCT_ENTITY,
                    identity=product.slug,
                    kind=UNEXPECTED,
                    message=f"Unexpected product '{product.name}' ({product.slug}).",
                )
            )

    return actual


def _check_variants(
    entry,
    rows,
    actual_designs,
    actual_products,
    store,
    mismatches,
    *,
    ignore_extra,
):
    expected = {}
    expected_skus = {}
    for row in rows:
        product_key = (_design_key(row.supplier.name, row.supplier_design_name), row.category.slug)
        variant_key = (product_key, row.option_key)
        design = actual_designs.get(product_key[0])
        expected_sku = None
        if design is not None:
            expected_sku = normalize_sku(
                build_sku(
                    row.category.sku_code,
                    design.number,
                    row.category.option_schema,
                    row.option_values,
                )
            )

        if variant_key in expected:
            identity = expected_sku or _variant_identity(row)
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=VARIANT_ENTITY,
                    identity=identity,
                    kind=DUPLICATE,
                    message=(
                        f"Duplicate row for {_product_identity(row)} with the same "
                        f"option values ({_options(row.option_values)})."
                    ),
                )
            )
            if expected_sku is not None:
                mismatches.append(
                    Mismatch(
                        store=entry.slug,
                        entity=SKU_ENTITY,
                        identity=expected_sku,
                        kind=DUPLICATE,
                        message=f"Duplicate SKU '{expected_sku}' in the sheets.",
                    )
                )
            continue

        expected[variant_key] = (row, expected_sku)
        if expected_sku is None:
            continue
        previous = expected_skus.get(expected_sku)
        if previous is not None:
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=SKU_ENTITY,
                    identity=expected_sku,
                    kind=DUPLICATE,
                    message=(
                        f"SKU '{expected_sku}' is generated by more than one row: "
                        f"{_product_identity(previous[0])} and {_product_identity(row)}."
                    ),
                )
            )
        else:
            expected_skus[expected_sku] = (row, expected_sku)

    variants = list(ProductVariant.objects.filter(store=store).select_related("product"))
    actual_by_sku = {}
    actual_by_options = {}
    sku_counts = defaultdict(int)
    for variant in variants:
        sku = normalize_sku(variant.sku)
        actual_by_sku[sku] = variant
        actual_by_options[(variant.product_id, _option_key(variant.option_values))] = variant
        sku_counts[sku] += 1

    for sku, count in sorted(sku_counts.items()):
        if count > 1:
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=SKU_ENTITY,
                    identity=sku,
                    kind=DUPLICATE,
                    message=f"SKU '{sku}' appears on {count} stored variants.",
                )
            )

    accounted = set()
    for (product_key, option_key), (row, expected_sku) in expected.items():
        identity = expected_sku or _variant_identity(row)
        product = actual_products.get(product_key)
        if product is None:
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=VARIANT_ENTITY,
                    identity=identity,
                    kind=MISSING,
                    message=f"Missing variant '{identity}'.",
                )
            )
            if expected_sku is not None:
                mismatches.append(
                    Mismatch(
                        store=entry.slug,
                        entity=SKU_ENTITY,
                        identity=expected_sku,
                        kind=MISSING,
                        message=f"Missing SKU '{expected_sku}'.",
                    )
                )
            continue

        candidate_by_sku = actual_by_sku.get(expected_sku) if expected_sku else None
        if candidate_by_sku is not None and candidate_by_sku.product_id != product.pk:
            accounted.add(candidate_by_sku.pk)
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=SKU_ENTITY,
                    identity=expected_sku,
                    kind=COLLISION,
                    message=(
                        f"SKU '{expected_sku}' belongs to another product "
                        f"('{candidate_by_sku.product.name}')."
                    ),
                )
            )
            candidate_by_sku = None

        variant = actual_by_options.get((product.pk, option_key)) or candidate_by_sku
        if variant is None:
            mismatches.append(
                Mismatch(
                    store=entry.slug,
                    entity=VARIANT_ENTITY,
                    identity=identity,
                    kind=MISSING,
                    message=f"Missing variant '{identity}'.",
                )
            )
            if expected_sku is not None:
                mismatches.append(
                    Mismatch(
                        store=entry.slug,
                        entity=SKU_ENTITY,
                        identity=expected_sku,
                        kind=MISSING,
                        message=f"Missing SKU '{expected_sku}'.",
                    )
                )
            continue

        accounted.add(variant.pk)
        _compare_field(
            entry,
            VARIANT_ENTITY,
            identity,
            variant,
            "option_values",
            row.option_values,
            mismatches,
        )
        if expected_sku is not None:
            _compare_field(
                entry,
                SKU_ENTITY,
                expected_sku,
                variant,
                "sku",
                expected_sku,
                mismatches,
            )
        for field_name in VARIANT_FIELDS:
            _compare_field(
                entry,
                VARIANT_ENTITY,
                identity,
                variant,
                field_name,
                getattr(row, field_name),
                mismatches,
            )
        _compare_field(entry, VARIANT_ENTITY, identity, variant, "is_active", True, mismatches)

    if ignore_extra:
        return
    for variant in variants:
        if variant.pk in accounted:
            continue
        sku = normalize_sku(variant.sku)
        mismatches.append(
            Mismatch(
                store=entry.slug,
                entity=VARIANT_ENTITY,
                identity=sku,
                kind=UNEXPECTED,
                message=f"Unexpected variant '{variant.product.name}' ({sku}).",
            )
        )
        mismatches.append(
            Mismatch(
                store=entry.slug,
                entity=SKU_ENTITY,
                identity=sku,
                kind=UNEXPECTED,
                message=f"Unexpected SKU '{sku}'.",
            )
        )


def _compare_field(entry, entity, identity, instance, field_name, expected, mismatches):
    _compare_values(
        entry, entity, identity, field_name, getattr(instance, field_name), expected, mismatches
    )


def _compare_values(entry, entity, identity, field_name, actual, expected, mismatches):
    if actual == expected:
        return
    mismatches.append(
        Mismatch(
            store=entry.slug,
            entity=entity,
            identity=identity,
            kind=CHANGED,
            field=field_name,
            expected=expected,
            actual=actual,
            message=(
                f"Changed {entity} '{identity}': {field_name} is {_show(actual)}, "
                f"expected {_show(expected)}."
            ),
        )
    )


def _design_key(supplier_name, supplier_design_name):
    return (supplier_name.casefold(), " ".join(supplier_design_name.split()).casefold())


def _design_identity(supplier_name, supplier_design_name):
    return f"{supplier_name} / {' '.join(supplier_design_name.split())}"


def _product_identity(row):
    return f"{_design_identity(row.supplier.name, row.supplier_design_name)} / {row.category.slug}"


def _variant_identity(row):
    return f"{_product_identity(row)} ({_options(row.option_values)})"


def _option_key(option_values):
    return tuple(sorted((option_values or {}).items()))


def _options(option_values):
    return ", ".join(f"{code}={value}" for code, value in sorted((option_values or {}).items()))


def _show(value):
    return json.dumps(_json_value(value), ensure_ascii=False, sort_keys=True)


def _json_value(value):
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_value(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    return str(value)
