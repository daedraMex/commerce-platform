# Catalog contracts

The contracts of the catalog module, as merged code implements them (ADR-0031). Each
heading is a contract id for a ticket's **Contracts** section. A pull request that changes
one updates this file and every consumer in the same pull request.

## catalog.definition-file

**Owner:** #252 (Phase 6a `load_catalog_schema`)

A store's **catalog definition** is one versioned JSON file per store (GLOSSARY.md,
ADR-0024). It lists the store's suppliers and categories before its catalog rows are
imported, and it may evolve while the catalog is being finished.

```json
{
  "version": 1,
  "store": "home",
  "suppliers": ["Beka", "Por definir"],
  "categories": [
    {
      "slug": "frazada",
      "name": "Frazada",
      "sku_code": "FRZ",
      "shape": "rectangle",
      "label_format": "standard_2x1",
      "option_schema": [
        {
          "code": "size",
          "label": "Size",
          "values": [
            {"code": "IND", "label": "Individual", "width_cm": 150, "height_cm": 200},
            {"code": "MAT", "label": "Matrimonial", "width_cm": 195, "height_cm": 220}
          ]
        }
      ],
      "attribute_schema": [
        {
          "code": "material",
          "label": "Material",
          "type": "text",
          "choices": [],
          "required": true
        }
      ]
    }
  ]
}
```

**Top level**

| Key | Required | Meaning |
|---|---|---|
| `version` | no, defaults to `1` | Format version. Only `1` is accepted; another number is rejected as unsupported. |
| `store` | no | Store slug the file belongs to. When present it must equal `--store`, so a file cannot be loaded into another store by mistake. |
| `suppliers` | yes | List of suppliers. |
| `categories` | yes | List of categories. |

Unknown top-level keys are ignored, so an evolving file can carry comments-like metadata
without breaking the command. The lists may be empty.

**Suppliers**

- Each entry is either a supplier name (`"Beka"`) or an object with a `name`
  (`{"name": "Beka"}`).
- Names are trimmed and matched exactly, as `import_catalog` matches them; two entries with
  the same name are rejected.
- The command always makes sure the glossary's placeholder supplier **"Por definir"**
  exists, even when the file omits it.
- An existing supplier is never deleted or deactivated by this command; the file has no
  active flag.

**Categories**

| Key | Required | Meaning |
|---|---|---|
| `slug` | yes | Identity of the category in its store; normalized the same way as `Category.slug`. Two entries that normalize to the same slug are rejected. |
| `name` | yes | Display name. |
| `sku_code` | yes | Uppercased SKU prefix. A used code cannot change (see below). |
| `shape` | no, defaults to `rectangle` | `rectangle` or `contour` (`Category.Shape`). |
| `label_format` | no, defaults to `standard_2x1` | `standard_2x1` or `keychain_tag`; the size of a piece's product label. A pack always uses `standard_2x1`. |
| `option_schema` | no, defaults to `[]` | ADR-0024 option schema, validated before anything is written. |
| `attribute_schema` | no, defaults to `[]` | ADR-0024 attribute schema, validated before anything is written. |

Unknown category keys are ignored. As a convenience, `categories` may also be a JSON
object keyed by slug; the canonical form is the list shown above.

A keychain category that sells pieces and packs uses the reserved `presentation`
and `MIX` values:

```json
{
  "slug": "llavero-demon-slayer",
  "name": "Llavero Demon Slayer",
  "sku_code": "LDS",
  "shape": "contour",
  "label_format": "keychain_tag",
  "option_schema": [
    {
      "code": "presentation",
      "label": "Presentation",
      "values": [
        {"code": "PZA", "label": "Piece", "pieces": 1},
        {"code": "MDC", "label": "Half dozen", "pieces": 6},
        {"code": "DOC", "label": "Dozen", "pieces": 12}
      ]
    },
    {
      "code": "character",
      "label": "Character",
      "values": [
        {"code": "TANJIRO", "label": "Tanjiro"},
        {"code": "NEZUKO", "label": "Nezuko"},
        {"code": "MIX", "label": "Assorted"}
      ]
    }
  ],
  "attribute_schema": []
}
```

## catalog.label-format

**Owner:** Phase 4c

`Category.label_format` is the size a category gives its **product labels**
(GLOSSARY.md): `standard_2x1` (the default) or `keychain_tag`. It is set by the
`catalog.definition-file` and validated with the rest of the category.

- A piece variant whose category is `keychain_tag` is printed on the 63x22 mm
  tag with the short label link (`labels.short-link`).
- Every pack variant, and every piece variant of a `standard_2x1` category, is
  printed on the 51x25 mm label with the normal label link.
- The field is staff configuration; it is not exposed by the public catalog API.

## catalog.presentation

**Owner:** Phase 4c

The category option schema uses two reserved codes, validated before anything is
written:

- `presentation`: the option that tells a piece from a pack. Every value of the
  `presentation` option carries a positive integer `pieces`; `PZA` means one
  piece. Other options reject `pieces`. The initial values are `PZA` (1), `MDC`
  (6) and `DOC` (12); another pack size is data with its own `pieces`.
- `MIX`: the value of a **mixed pack** (GLOSSARY.md). It may appear in at most
  one option other than `presentation` in a category's schema; a variant that
  uses it must also have `presentation` and a value other than `PZA`; every
  other option is fixed. A product without a `presentation` option has only
  pieces and never uses `MIX`. A variant with `presentation = PZA` never uses
  `MIX`.
- `build_sku` includes both reserved values like any other option code; the
  existing SKU-overlap check sees them.

A pack is a variant with `presentation` other than `PZA` (ADR-0039). Its pieces'
labels are not printed while it is sealed; opening it is the Phase 5 Open box
movement.

## catalog.label-code

**Owner:** Phase 4c

`ProductVariant.label_code` is the **label code** (GLOSSARY.md): exactly four
symbols from the 29-symbol alphabet, stored uppercase, unique across every store
ignoring case, never changed and never reused. It is generated lazily and
idempotently by `CatalogService.ensure_label_code` the first time a keychain-tag
piece's short label is requested, under a row lock and a case-insensitive global
uniqueness constraint. Only a piece variant of a `keychain_tag` category may get
one; a pack variant and a `standard_2x1` piece are refused. The field is never
exposed by the public catalog API. The route that uses it is `labels.short-link`.

## catalog.published

**Owner:** Phase 4c

A product is **published** (GLOSSARY.md) for the storefront separately from being
active for in-person sales.

- `Product.is_published` defaults to `false`. A new product is active for the
  shop but hidden from the public catalog.
- Public product queries (list, detail, search and collections) include a product
  only when it is published, active, and its category is active; its variants
  also filter on active. The public variant lookup does not require publication.
- Staff catalog endpoints show published and unpublished products, and the staff
  product payload carries `is_published`.
- The label redirects, the in-person flow and the Phase 5c checkout use `active`,
  not `published`: a piece can be in the shop before its product is published
  online.
- Publishing requires an approved cover: an active `ProductMedia` with role
  `main`, the same image the staff photo screen treats as the main image. The
  staff use case checks it; a product without one cannot become published.
- Staff publish or unpublish one product through the existing product `PATCH`
  with `is_published`, or one or several in one action with
  `POST /api/v1/staff/products/publish/` and `{"product_ids": [...],
  "is_published": true}` (`false` unpublishes). An action is atomic: an unknown
  product id or a missing cover rejects the whole request. The response lists the
  products in request order.
- A published product that loses its active main image is unpublished in the same
  transaction that removes it, while staying active for the shop. Removing the last
  image, deactivating the main image, or reordering an empty carousel removes the
  cover; removing the cover when another active image remains promotes that image, so
  the product stays published. Replacing the cover with another active main image keeps
  it published.
- The automatic unpublish writes a `CHANGE` entry for the product in the product audit
  log (Django's admin `LogEntry`), naming the staff user whose action removed the cover.
- The Phase 4c data migration publishes only active products that already have an
  approved cover. Every other product, including the Phase 6a sample products
  without photos, stays unpublished.

## catalog.load-schema-command

**Owner:** #252

```text
load_catalog_schema --store <slug> --file <catalog-definition.json> [--dry-run]
```

- Requires an existing active store; an unknown or inactive slug fails with `CommandError`.
- Reads a `catalog.definition-file`, validates its JSON shape and every category schema,
  then applies the whole file in one transaction.
- **Identity and upsert:** suppliers by exact `name`, categories by normalized `slug`.
  Existing rows get the file's name, `sku_code`, shape, label format and schemas. Rows missing
  from the file are left untouched, never deleted or deactivated, so the command converges on
  re-run and is safe while the file evolves.
- **Never change a used `sku_code`:** the model rejects a change when any variant was
  generated from it, and the command turns that into a clear `CommandError`. Before the
  first variant it may change, which is what lets a schema be fixed while the catalog is
  being finished.
- **Validate first, write once:** an invalid file, schema, duplicate slug/supplier, or a
  change that would invalidate an existing product or variant rejects the whole load with
  `CommandError`; nothing is written, including the placeholder supplier.
- **Diff report:** prints category/supplier create, update and unchanged counts plus, for
  each category, its created values or the exact `field: old -> new` changes.
- **`--dry-run`:** prints the same diff and writes nothing, including no placeholder
  supplier, no category and no supplier. It still runs every validation, so a used
  `sku_code` change is refused in a dry run too.

## catalog.import-manifest

**Owner:** #258 (Phase 6a `verify_catalog_import`)

The **import manifest** is one JSON file that names the stores of a one-time initial load
and points at each store's catalog definition and rows CSV.

```json
{
  "version": 1,
  "stores": [
    {
      "slug": "home",
      "active": true,
      "definition": "home/catalog.definition.json",
      "rows": "home/catalog.rows.csv"
    }
  ]
}
```

| Key | Required | Meaning |
|---|---|---|
| `version` | no, defaults to `1` | Format version. Only `1` is accepted; another number is rejected. |
| `stores` | yes | List of store entries. |

Each store entry has:

| Key | Required | Meaning |
|---|---|---|
| `slug` | yes | Store slug to verify. |
| `active` | no, defaults to `true` | Expected `Store.is_active`. |
| `definition` | yes | Path to a `catalog.definition-file`. |
| `rows` | yes | Path to the store's one-row-per-variant CSV, as `import_catalog` reads it. |

Relative `definition` and `rows` paths resolve from the manifest's directory; absolute
paths are used as given. Unknown keys are ignored. For convenience `stores` may also be
an object keyed by slug, and the aliases `store`, `is_active`, `catalog_definition`,
`schema`, `csv` and `rows_csv` are accepted, but the canonical form above is the one to
write. A repeated store slug or a missing required key rejects the whole manifest before
any comparison.

## catalog.verify-import-command

**Owner:** #258

```text
verify_catalog_import --manifest <catalog-manifest.json> [--json] [--ignore-extra]
```

- **Read-only:** it never creates, updates or deletes a store, category, supplier, design,
  product, variant, collection or media row; it writes only the report to stdout.
- **Source of truth:** the manifest stores, their `catalog.definition-file` and their rows
  CSV, parsed with the same rules as `load_catalog_schema` and `import_catalog`. Images
  are excluded because photos are taken in production.
- **Compared:** each manifest store exists and has the expected `is_active`; categories
  exist with the same name, `sku_code`, shape, label format and schemas; suppliers exist and
  are active;
  designs, products and variants derived from the rows exist and are active, with the
  same `option_values`, `price`, `compare_at_price`, `cost`, dimensions, product
  attributes and description. Each variant's SKU is rebuilt from its category, its
  design number and its options.
- **Mismatch classes:** missing, unexpected and changed rows in every compared entity;
  invalid CSV rows; duplicate SKUs generated by the sheets; and an expected SKU already
  stored on a variant of another product (a collision).
- **`--ignore-extra`:** leaves out mismatches where the database has a category, supplier,
  design, product or variant that the sheets do not list, so the command can be re-run
  after Phase 4c adds products. Missing, changed, invalid, duplicate and collision
  mismatches still fail.
- **Exit status:** zero when there is no mismatch; otherwise it prints every mismatch and
  exits nonzero with a `CommandError`.
- **`--json`:** prints a deterministic JSON object instead of the human report:
  `version`, `ok`, `stores_checked`, `mismatch_count`, and a `mismatches` list whose
  entries carry `store`, `entity`, `identity`, `kind`, `field`, `expected`, `actual` and
  `message`. `expected` and `actual` are JSON values, with decimals rendered as strings.

## catalog.staff-products

**Owner:** #325 (Phase 4c product entry)

Staff create and edit products from Quetzal through store-scoped endpoints guarded by
`catalog.manage` (through the Authorizer). Every call requires the `X-Store` header.

- `GET /api/v1/staff/categories/` returns the store's active categories with the option
  values (including `pieces` for a `presentation`) and the attribute schema the entry
  screen needs. It is the staff-facing counterpart of the public category list. Listing
  needs `catalog.manage`.
- `POST /api/v1/staff/categories/` takes `{name, sku_code, shape, label_format, options,
  attributes}` and returns the created `StaffCategory`. Creating a category needs the
  owner-only `catalog.manage_categories` permission through the Authorizer.
  - `sku_code` is exactly three uppercase A–Z letters. It is unique within the store
    ignoring case, and the check counts inactive categories too: a deactivated category may
    have labels printed with that prefix, so the prefix is never reused. A duplicate returns
    `400` with the stable code `category_sku_code_taken`; the same code in another store is
    allowed.
  - A duplicate name or slug within the store returns `400` with the stable code
    `category_name_taken`.
  - The model's `clean()` validates the option schema (presentation `pieces`, `PZA` is one
    piece, size dimensions, `MIX` in at most one non-presentation option), the attribute
    schema, and the SKU overlap with the store's other categories. A rejected schema returns
    `400` with `validation_error`.
- `GET /api/v1/staff/suppliers/` returns the store's active suppliers as `id` and `name`
  in name order, for the entry screen's supplier selector. It never returns another
  store's suppliers.
- `POST /api/v1/staff/suppliers/` takes `{name}`, trims it and collapses its spaces, and
  returns `{id, name}`. A new supplier returns `201`. Deduplication is by store, ignoring
  case and spacing, under the store lock: an active supplier with that name returns `200`
  with its record (an active match is preferred over an inactive one), and an inactive one
  is reactivated and returned `200` only when no active match exists. The placeholder
  name "Por definir" is reserved and returns `400` with the stable code
  `supplier_name_reserved`. Another store's supplier is never returned, reused or
  created.
- `POST /api/v1/staff/products/` creates a product with its category, name, description,
  attributes, optional `supplier` and one or more variants in one transaction. The request
  never carries a SKU: each variant gets one from `build_sku` using its category's
  `sku_code`, the product's design number and its option values. The `supplier` is an
  active supplier id of the request's store; another store's or an inactive supplier is
  rejected with `400` and nothing is saved. Without a supplier the product gets or reuses
  a design for the placeholder supplier "Por definir" named after the product, so a staff
  member never types a SKU and may leave the supplier as "Por definir".
- `PATCH /api/v1/staff/products/{id}/` edits the name, description, attributes, active
  flag, published flag and each variant's `price`, `compare_at_price` and `cost`. The
  store, the category, the design and the SKU never change, and option values are not
  editable.
- `POST /api/v1/staff/products/{id}/variants/` adds a variant later with its option
  values, price and optional costs; it generates the SKU the same way.
- `POST /api/v1/staff/products/{id}/variants/{variant_id}/deactivate/` sets
  `is_active=false`; variants are never deleted.
- A variant with `presentation` other than `PZA` is a pack and a variant that uses `MIX`
  is a mixed pack, as `catalog.presentation` defines; the same rule validation rejects a
  `MIX` piece or a product without presentation. A product without presentation has only
  pieces.
- The response of every write is the staff product detail, which now includes each
  active variant's `id`, `option_values`, generated `sku`, prices, cost and active flag,
  plus the product's description, attributes and supplier (`id` and `name`). The entry
  flow goes to the photo flow after saving, and each variant links to its own photo
  submission.
