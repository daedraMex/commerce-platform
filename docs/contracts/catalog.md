# Catalog contracts

The contracts of the catalog module, as merged code implements them (ADR-0031). Each
heading is a contract id for a ticket's **Contracts** section. A pull request that changes
one updates this file and every consumer in the same pull request.

## catalog.sections

**Owner:** #395 (Phase 7 catalog sections)

A **section** (GLOSSARY.md, ADR-0042) is a brand area inside one store and sits between
`Store` and `Category`. Sections are data, like stores and categories: never hardcode a
section name, slug or brand color.

- **Ownership:** a section belongs to exactly one store (`Store` foreign key, `PROTECT`)
  and never changes its store or is deleted. A section is deactivated with `is_active=false`
  and never deleted.
- **Slug:** unique within the store, normalized the same way as `Category.slug`, and
  immutable once created because the section page is the permanent link in its social
  bios. A section slug never contains `p` as its route segment: it may not be `p`
  (ignoring case), the segment of the product page `/chirgo/p/<slug>`; a slug such as
  `pamika` is valid.
- **Identity only:** a section has no categories, products, inventory or WhatsApp number
  of its own. Its categories carry the relationship; its products belong to it through
  their category.

| Field | Type | Rules |
|---|---|---|
| `name` | string | Required, non-empty display name. |
| `slug` | string | Required, unique per store, normalized slug, never `p`; immutable. |
| `description` | text | Optional, defaults to empty. |
| `logo_url` | string or null | Optional logo image URL; only an absolute `https://` URL is accepted, any other scheme or a relative URL is rejected. The field carries no hardcoded brand asset. |
| `brand_colors` | JSON object | Brand colors as data: a JSON object mapping color-role tokens to lowercase six-digit hex colors such as `#8b5e3c`; defaults to `{}`. |
| `tiktok_url` | string or null | Optional TikTok profile URL; only an absolute `https://` URL is accepted. |
| `instagram_url` | string or null | Optional Instagram profile URL; only an absolute `https://` URL is accepted. |
| `is_active` | boolean | Defaults to `true`. An inactive section is hidden from the storefront; its page returns not found. |

A section has **no WhatsApp number**: the store has one WhatsApp number, resolved through
the public store profile (`catalog.storefront-catalog`).

**Categories and products:**

- Every category requires a section of the same store, and the section must be active
  when the category is created or its section is assigned.
- A category may move between active sections of the same store. Its products follow it
  to the new section; their history in orders is unaffected.
- A product never stores or edits a section. Its section is always derived from
  `product.category.section`, so moving a category changes the section of all its
  products without editing any product.
- Deactivating a section leaves its categories and products in place; they simply become
  publicly invisible. Staff still see them with the inactive section flag.
- A section is **publicly visible** only when it is active and has at least one publicly
  visible product (as defined in `catalog.published`). An inactive or empty section is
  absent from the public sections list and its section page returns not found.

## catalog.storefront-catalog

**Owner:** #395 (Phase 7 storefront catalog)

The public catalog payloads and endpoints the storefront reads. Every endpoint is under
`/api/v1/catalog/`, is public (`AllowAny`), and is store-scoped through the `X-Store`
header (ADR-0016): a missing, invalid or unknown store returns the standard `400` store
problem details, and every query filters by `request.store` so another store's sections,
categories, collections or products never appear. A missing or other-store
resource returns `404` with code `not_found`.

**Visibility:**

- A **publicly visible product** is published, active, in an active category, in an
  active section, and has at least one active variant (`catalog.published`).
- A **publicly visible section** is active and has at least one publicly visible product.
- A public collection is visible as already defined; on a section page only active
  collections with at least one publicly visible product of that section are shown.

**Section brand payload.** The public brand data of a section is:

```json
{
  "name": "Kawaii",
  "slug": "kawaii",
  "description": "Stationery, stickers and notebooks.",
  "logo_url": "https://media.example.com/brands/kawaii.png",
  "brand_colors": {"primary": "#ff8fb1", "accent": "#fff0f5"},
  "tiktok_url": "https://www.tiktok.com/@kawaii",
  "instagram_url": "https://www.instagram.com/kawaii"
}
```

The public payload omits `is_active` because only active sections are public; the staff
payload carries it (`catalog.staff-products`). `logo_url`, `tiktok_url` and
`instagram_url` are absolute `https://` URLs or `null`.

**Endpoints:**

- `GET /api/v1/catalog/store/` — the store profile: `{name, slug, whatsapp_number}`.
  `name` and `slug` are the store's own data. `whatsapp_number` is the **resolved**
  WhatsApp number: `Store.whatsapp_number` when set, otherwise the shared
  `LABEL_WHATSAPP_NUMBER` setting, normalized to digits with country code; it is `null`
  when neither is configured. It has no section-level override.
- `GET /api/v1/catalog/sections/` — the store's publicly visible sections in name order
  (unpaginated), each with the section brand data above.
- `GET /api/v1/catalog/sections/<slug>/` — one publicly visible section. An unknown,
  other-store, inactive or empty section returns `404` `not_found`. The payload is the
  section brand data plus `collections` only:
  - `collections`: the store's active collections that contain at least one publicly
    visible product whose category belongs to this section, in name order, each as
    `{name, slug, description}`. A collection may cross sections, but it is listed here
    only when it has a publicly visible product of this section.
  It has no `products` list: the section page reads its products from the paginated
  `GET /api/v1/catalog/products/?section=<slug>` (newest first), so a large section is
  never returned unpaginated.
- `GET /api/v1/catalog/products/?section=<slug>` — the products list gains a `section`
  query filter on the derived category section slug. It combines with `category`,
  `search` and `collection` using AND; an unknown or inactive section yields an empty
  page. Ordering is the collection's curated order when `collection` is given and newest
  first otherwise. The section page calls it without `collection`.
- `GET /api/v1/catalog/products/` and `GET /api/v1/catalog/products/<slug>/` — every
  public product summary and product detail now carries a `section` summary
  `{"name": "<section name>", "slug": "<section slug>"}` derived from its category. The
  product summary in the public variant lookup carries the same `section` summary.
- `GET /api/v1/catalog/categories/` — remains the store's active categories in name
  order, now restricted to categories whose section is active.

## catalog.definition-file

**Owner:** #252 (Phase 6a `load_catalog_schema`)

A store's **catalog definition** is one versioned JSON file per store (GLOSSARY.md,
ADR-0024). It lists the store's sections, suppliers and categories before its catalog
rows are imported, and it may evolve while the catalog is being finished.

```json
{
  "version": 1,
  "store": "chirgo",
  "sections": [
    {
      "slug": "abrigadita",
      "name": "Abrigadita",
      "description": "Home and blankets.",
      "logo_url": null,
      "brand_colors": {"primary": "#8b5e3c", "accent": "#f4e1c1"},
      "tiktok_url": "https://www.tiktok.com/@abrigadita",
      "instagram_url": "https://www.instagram.com/abrigadita"
    }
  ],
  "suppliers": ["Beka", "Por definir"],
  "categories": [
    {
      "slug": "frazada",
      "name": "Frazada",
      "section": "abrigadita",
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
| `sections` | yes | List of sections of the store. Every category must reference one of these sections. The list may be empty only when `categories` is empty. |
| `suppliers` | yes | List of suppliers. |
| `categories` | yes | List of categories. |

Unknown top-level keys are ignored, so an evolving file can carry comments-like metadata
without breaking the command. Two entries that normalize to the same section slug reject
the whole file before anything is written.

**Sections**

- Each entry is an object describing one section of the store (`catalog.sections`).
- A section slug is normalized the same way as `Section.slug`; two entries that normalize
  to the same slug reject the whole file. A slug that normalizes to `p` (the reserved
  product-route segment, ignoring case) is rejected.
- Unknown section keys are ignored.
- `logo_url`, `tiktok_url` and `instagram_url` accept only absolute `https://` URLs (or
  `null`). Any other scheme such as `javascript:` or `http:`, or a relative URL, rejects
  the whole definition file before anything is written.

| Key | Required | Meaning |
|---|---|---|
| `slug` | yes | Identity of the section in its store; normalized slug, never `p`. |
| `name` | yes | Non-empty display name. |
| `description` | no, defaults to `""` | Text description. |
| `logo_url` | no, defaults to `null` | Optional logo image URL, or `null`; when set, only an absolute `https://` URL. |
| `brand_colors` | no, defaults to `{}` | Brand colors as data: a JSON object mapping color-role tokens to lowercase six-digit hex colors (`#rrggbb`). No color is hardcoded. |
| `tiktok_url` | no, defaults to `null` | Optional TikTok URL, or `null`; when set, only an absolute `https://` URL. |
| `instagram_url` | no, defaults to `null` | Optional Instagram URL, or `null`; when set, only an absolute `https://` URL. |
| `is_active` | no, defaults to `true` | Active flag. A section omitted from the file is never deactivated by a load; a listed section updates its flag from the file. |

A section entry never carries a WhatsApp number; WhatsApp is store-wide.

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
| `section` | yes | Slug of the active section the category belongs to, matching a section declared in this file's `sections` list (normalized the same way). An unknown section reference or an inactive target rejects the whole file before anything is written. |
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
  "section": "charmy",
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
  (6) and `DOC` (12); another pack size is data with its own `pieces`. Once at
  least one variant of the category uses a presentation value, its `pieces` is
  fixed: changing it is rejected (with the value code, old and new piece
  counts, a variant SKU and a suggestion to add a new value such as `MED` = 6);
  changing the `pieces` of an unused value or adding a new value with its own
  `pieces` is allowed while variants exist.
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
- Public product queries (list, detail, search, collections and section pages) include a
  product only when it is published, active, its category is active, its category's
  section is active (`catalog.sections`), and it has at least one active variant; its
  variants also filter on active. The public variant lookup does not require publication
  and does not require the category's section to be active: it requires the product, its
  category and the variant to be active. Deactivating a section only hides it from the
  online storefront; section state never decides whether a label is valid, so its
  physical pieces keep selling in person and the label still resolves.
- A section is publicly visible only when it is active and has at least one publicly
  visible product. An inactive or empty section is hidden from the public catalog and its
  section page returns not found. Public categories are the active categories of active
  sections.
- Staff catalog endpoints show published and unpublished products, including products in
  inactive sections, and the staff product payload carries `is_published` and the derived
  `section` summary.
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
- Reads a `catalog.definition-file`, validates its JSON shape, sections and every category
  schema, then applies the whole file in one transaction.
- **Identity and upsert:** sections by normalized `slug`, suppliers by exact `name`, and
  categories by normalized `slug`. Existing sections get the file's name, description,
  `logo_url`, `brand_colors`, `tiktok_url`, `instagram_url` and `is_active`; new sections
  default to active. Existing categories get the file's name, `section`, `sku_code`,
  shape, label format and schemas. Rows missing from the file are left untouched, never
  deleted or deactivated, so the command converges on re-run and is safe while the file
  evolves. Running the same definition twice reports every section and category as
  unchanged the second time and changes no row. A section that exists in the store but is
  missing from the file is neither deleted nor deactivated and keeps its categories.
- **Store isolation:** loading a store reads, writes and reports only that store's
  sections, categories and suppliers; another store's rows, even with the same section or
  category slugs, are never read, changed or reported.
- **Section references:** every category's `section` must name a section declared in the
  file's `sections` list, normalized the same way, and that section must be active in the
  resulting state. Duplicate section slugs, unknown section references and an inactive
  target section reject the whole file before anything is written.
- **Never change a used `sku_code`:** the model rejects a change when any variant was
  generated from it, and the command turns that into a clear `CommandError`. Before the
  first variant it may change, which is what lets a schema be fixed while the catalog is
  being finished.
- **Validate first, write once:** an invalid file, schema, duplicate slug/supplier, a
  section URL that is not an absolute `https://` URL, an unknown or inactive category
  section, or a change that would invalidate an existing product or variant rejects the
  whole load with `CommandError`; nothing is written, including the placeholder supplier
  and sections.
- **Diff report:** prints section, category and supplier create, update and unchanged
  counts plus, for each section and category, its created values or the exact
  `field: old -> new` changes (including a category's `section` change when it moves).
- **`--dry-run`:** prints the same diff, including the section create, update and
  unchanged counts, and writes nothing: no section, no category and no supplier, including
  no placeholder supplier. It still runs every validation, so a used `sku_code` change or
  an invalid section reference is refused in a dry run too.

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
- **Compared:** each manifest store exists and has the expected `is_active`; sections
  exist with the same name, description, `logo_url`, `brand_colors`, `tiktok_url`,
  `instagram_url` and `is_active` as their definition; categories exist with the same
  name, `sku_code`, shape, label format, schemas and section assignment (the section's
  slug); suppliers exist and are active;
  designs, products and variants derived from the rows exist and are active, with the
  same `option_values`, `price`, `compare_at_price`, `cost`, dimensions, product
  attributes and description. Each variant's SKU is rebuilt from its category, its
  design number and its options. Verification is store-scoped: verifying one store reads
  and reports only that store's sections, categories and suppliers; another store's rows,
  even with the same section or category slugs, are never read, compared or reported,
  and nothing in another store changes.
- **Mismatch classes:** missing, unexpected and changed rows in every compared entity
  (including a category's changed `section`); invalid CSV rows; duplicate SKUs generated
  by the sheets; and an expected SKU already stored on a variant of another product (a
  collision).
- **`--ignore-extra`:** leaves out mismatches where the database has a section, category,
  supplier, design, product or variant that the sheets do not list, so the command can be
  re-run after Phase 4c adds products. Missing, changed, invalid, duplicate and collision
  mismatches still fail.
- **Manifest format:** unchanged; `catalog.import-manifest` is the same manifest that
  points each store at its definition and rows CSV.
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

- `GET /api/v1/staff/sections/` returns the store's sections (active and inactive) in
  name order, each with the section identity fields (including `logo_url`,
  `brand_colors`, `tiktok_url`, `instagram_url`) and `is_active`. It never returns another
  store's sections. Listing needs `catalog.manage`.
- `GET /api/v1/staff/categories/` returns the store's active categories with the option
  values (including `pieces` for a `presentation`), the attribute schema the entry
  screen needs, and their section summary `{name, slug}`. It is the staff-facing
  counterpart of the public category list. Listing needs `catalog.manage`.
- `POST /api/v1/staff/categories/` takes `{name, section, sku_code, shape, label_format,
  options, attributes}` and returns the created `StaffCategory` with its section summary.
  Creating a category needs the owner-only `catalog.manage_categories` permission through
  the Authorizer.
  - `section` is the slug of an active section of the request's store. An unknown,
    inactive or other-store section is rejected with `400` and `validation_error`.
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
- `PATCH /api/v1/staff/categories/{id}/` edits a category of the request's store and
  returns the updated `StaffCategory`. It edits only `name` and `section`: any other
  field in the body (`sku_code`, `shape`, `label_format`, `attributes`, `options`, `slug`)
  returns `400` with code `validation_error`. It can move the category to another active
  section of the same store by setting `section` to that section's slug; its products
  follow the category to the new section because a product's section is derived, never
  stored or edited on the product. An unknown, inactive or other-store section returns
  `400` `validation_error`; a category of another store returns `404` `not_found`. The
  name keeps the per-store uniqueness rule of creation: renaming a category to the name
  of another category in the same store returns `400` with the stable code
  `category_name_taken` and changes nothing, while renaming it to its own current name
  stays allowed. Editing a category needs the owner-only `catalog.manage_categories`
  permission.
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
- `GET /api/v1/staff/products/` and `GET /api/v1/staff/products/{id}/` carry the
  product's derived `section` summary `{name, slug}` from its category (also on the
  staff product detail returned by every write). The staff product list accepts a
  `section=<slug>` filter matching the derived section slug within the request's store;
  it combines with the existing filters and never returns another store's products.
- `PATCH /api/v1/staff/products/{id}/` edits the name, description, attributes, active
  flag, published flag and each variant's `price`, `compare_at_price` and `cost`. The
  store, the category, the design, the derived section and the SKU never change, and
  option values are not editable. A product never stores or accepts a section; moving
  its category to another section moves it automatically.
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
