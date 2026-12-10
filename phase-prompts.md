# Phase prompts — commerce-platform

How to use each phase prompt with OpenCode (model: DeepSeek):

1. Paste the phase prompt and run `/grill-with-docs` on it until the open questions are settled.
2. Run `/to-spec` to turn the agreed result into a spec, then `/to-tickets` to split it.
3. Work ticket by ticket with `/implement`, review each diff with `/code-review`.
4. Close the phase with `/retro` and update `AGENTS.md` with anything learned.

Phases are numbered by topic, not by order. Work them in the order and tracks of
ROADMAP.md section 5: 4b, 6a, 4c, then four parallel tracks (backend 5 → 6 → 6b, in-store
5c, video 4d, storefront 7), then 8 and 5b. Do not start a phase until the phases it
depends on meet their "Done when" criteria. Every blocking edge between tracks is a
`Blocked by: #n` line (or a native GitHub dependency) in the blocked ticket, so the
factory never starts a ticket whose dependency is open and never stacks branches.

---

## AGENTS.md

The project instructions live in `AGENTS.md` at the repo root. Every phase prompt starts by reading it.

---

## Phase 0 — Planning

Run this phase in Claude Code (critical phase).

```
We are starting commerce-platform. Read AGENTS.md, ROADMAP.md and docs/agents/.

Decisions ALREADY TAKEN (do not reopen them; record each one as an ADR in docs/adr/):
1. One business today, SaaS later. Our own stores are the first rollout ring;
   new optional features ship behind per-store feature flags. The SaaS isolation model is
   decided later, with real usage data.
2. Stores are data (created with a create_store command), N stores supported.
   Every business table belongs to a Store.
3. Inventory is per store, addressed by Location (StockItem = variant + location).
   Transfers between stores are an outbound and an inbound movement.
4. Python 3.12 and Django 5.2 LTS, Django REST Framework as a thin layer.
5. Modular monolith; clean architecture only in modules with business rules
   (inventory, orders, payments, photos, agents).
6. Development workflow: OpenCode with DeepSeek, Matt Pocock skills in the repo,
   AGENTS.md as the single source of instructions; Claude Code plans critical
   phases and reviews PRs. No Gentle-AI SDD/ODD flows in this repo.
7. GitHub Issues as the tracker.
8. One themed Next.js storefront resolved by domain (not one app per store).
9. Ghosty Teams is a replaceable interface for @mentions; agent handles live in
   our AgentDefinition model.
10. Deploy: backend on a VPS with Dokploy, storefront on Vercel.

Run /wayfinder over the whole platform. The scope, in delivery order (see ROADMAP.md):
0. Planning
1. Skeleton: monorepo, Docker for PostgreSQL and Redis, Django with a custom User.
2. API foundation: DRF config, X-Store resolution, tests and CI.
3. Stores, per-store feature flags and store-scoped RBAC.
4. Catalog: categories, products, variants with SKU, media.
5. Inventory (locations) and orders with clean architecture.
6. Payments (Mercado Pago with OXXO) and deployment with Dokploy.
7. Themed storefront, first live with the home store.
8. More stores and channels: TikTok Shop sync, catalog feeds, conversion events.
9. Agent platform and Instagram publishing agent.
10. WhatsApp sales agent with human handoff and a conversation board.
11. Customer follow-up agent and WhatsApp campaigns.
12. Bundle suggestions.
13. Observability and hardening.
14. Mobile app with QR scanning and favorites.

I want a map of the decisions still OPEN, ordered by which phase they block.
Focus on phases 1 to 3; later phases only need their open questions listed.

Then run /grill-with-docs on the architecture so the domain vocabulary ends up in
GLOSSARY.md and the decisions above are recorded as ADRs.
Finally, run /to-spec and /to-tickets for Phase 1 only.
```

**Done when:** `GLOSSARY.md` and the ADRs exist, the open questions are listed per phase, and Phase 1 has tickets in GitHub Issues.

---

## Phase 1 — Skeleton

```
Phase 1 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: a runnable skeleton.
- Monorepo root with .gitignore (Python, Node, env files, OS files) and README.md.
- docker-compose.yml with postgres:16 (db/user/password: shop) and redis:7, with a
  named volume for PostgreSQL data.
- backend/ managed with uv (Python 3.12, pyproject.toml and a committed uv.lock), Django
  project in `config/`, modules in `apps/`.
- Settings read from backend/.env with django-environ; commit backend/.env.example.
- apps/accounts with a custom User model (email as USERNAME_FIELD) created BEFORE the
  first migration, registered in the admin.
- Dependencies in pyproject.toml: django>=5.2,<5.3 (LTS), djangorestframework, djangorestframework-simplejwt,
  drf-spectacular, django-filter, django-environ, psycopg[binary], celery, redis,
  pytest, pytest-django, factory-boy.

Do not add any other module yet.
```

**Done when:** you log into `/admin/` with your email and the first commit is made.

---

## Phase 2 — API foundation

```
Phase 2 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: the base every endpoint will build on.
- DRF settings: JWT auth (simplejwt), URL versioning under /api/v1/, default page-number
  pagination, django-filter backend, IsAuthenticated by default.
- A domain exception handler in config/exceptions.py that maps domain exceptions to HTTP
  status codes in one place (start with PermissionDenied -> 403 and NotFound -> 404).
  Every error response is RFC 9457 problem details (type, title, status, detail) plus a
  stable `code`.
  Shared domain exceptions live in apps/shared/domain/exceptions.py.
- OpenAPI schema and docs with drf-spectacular at /api/v1/schema/ and /api/v1/docs/.
- Health endpoints at /api/v1/health/live/ (liveness, no dependency checks) and
  /api/v1/health/ready/ (readiness, checks PostgreSQL and Redis), both public.
- Middleware that reads the X-Store header into `request.store_slug`; it never resolves
  `request.store`. Store-scoped views opt in through a shared mixin (not a permission
  class) that resolves the store after authentication and permissions; the Store model
  arrives in Phase 3, so design the resolver to be swapped later.
  Endpoints are global by default (health, auth, docs); store-scoped views opt in, and
  only they reject a missing X-Store with 400 (`store_header_missing`); a malformed slug
  is rejected with 400 (`store_header_invalid`).
- pytest configured with pytest-django; tests/unit and tests/api folders; one test per item.
- Ruff for linting and formatting, with a pre-commit hook.
- GitHub Actions workflow that runs ruff and pytest on every pull request, with a
  PostgreSQL service container.
```

**Done when:** `/api/v1/docs/` opens, the tests pass and CI is green on a PR.

---

## Phase 3 — Stores and RBAC

```
Phase 3 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: stores and store-scoped role-based access control.
- apps/stores: Store (slug unique, name, domain) and a `create_store` management command.
  The `anime`, `kawaii`, `llaveros` and `home` stores are created with that command, never
  with a migration.
- Per-store feature flags: StoreFeatureFlag (store, code, enabled, unique store+code) and a
  service to ask whether a flag is on for a store. No third-party flag library.
- Update the X-Store middleware to load the Store; unknown or missing store returns 400
  for store-scoped endpoints.
- In apps/accounts: Permission (code unique, description), Role (name unique,
  permissions M2M), StoreMembership (user, store, role, is_active, unique user+store).
- Customers have no membership; only staff do.
- Seed roles with a data migration: owner, store_admin, content_editor, warehouse, support.
  Seed the first permission codes needed by later phases (orders.place_manual,
  orders.refund, inventory.adjust, catalog.manage, social.approve_post).
- An Authorizer port in apps/shared/domain/ports.py with `require(user, store, permission)`
  and a MembershipAuthorizer implementation that raises PermissionDenied.
- A DRF permission class IsStoreStaff as a first barrier.
- Admin screens for roles and memberships.
- Unit tests for MembershipAuthorizer and API tests proving a user with a role in one
  store cannot act on another store.
```

**Done when:** the cross-store permission tests pass.

---

## Phase 4 — Catalog

```
Phase 4 of commerce-platform. Read AGENTS.md, GLOSSARY.md, ADR-0023 and ADR-0024.

Goal: the product catalog, managed by the platform operator in the admin, loaded in bulk
with import_catalog, and readable through the API.
- apps/catalog (plain Django, no clean architecture). Every model belongs to a store,
  directly or through its parent; nothing is deleted except the ProductMedia link
  (is_active, PROTECT foreign keys).
  - Supplier: store, name, is_active.
  - Design: store, number (unique per store, assigned in order on creation, never edited
    or reused, shown as 5 digits), name, supplier, supplier_design_name (unique per
    supplier).
  - Category (flat, no parent): store, name, slug (unique per store), sku_code, shape
    (rectangle or contour), attribute and option schema in our own format (ADR-0024; size
    values carry width_cm and height_cm), is_active. A schema edit that would invalidate
    an active product, or remove or rename an option value code in use, is rejected.
  - Product: store, category, design, name (category name + design name by default),
    slug (unique per store, generated without accents, editable), description,
    attributes, is_active, timestamps. Category and design are read-only once it has
    variants.
  - ProductVariant: product, store (denormalized, must match), sku, option values,
    price, compare_at_price, cost, weight_grams, package_length_cm, package_width_cm,
    package_height_cm (shipping fields optional until Phase 6b), is_active.
    SKU = <category sku_code>-<design number>-<option value codes> (FRZ-00012-MAT,
    ALM-00012-FIG-80), generated on creation, unique per store ignoring case (stored
    uppercase), never changed or reused; typed by hand only for a product without a
    design. Option values are read-only once created. Stock is NOT here (Phase 5).
  - Prices (ADR-0023): MXN, 2 decimals; price > 0 and compare_at_price empty or greater,
    both with IVA; cost >= 0, required, without IVA. One validator used by the admin and
    both commands.
  - Collection: store, name, slug (unique per store), description, supplier (optional),
    is_active, ordered products (a product may be in several or none).
  - Media: store, storage_key (stores/<store_id>/media/<sha256>.<ext>, content hash unique
    per store), mime_type, alt_text, width, height (read with Pillow), metadata.
    JPEG, PNG or WebP up to 10 MB.
  - ProductMedia: product, variant (nullable), media of the same store, role (main or
    gallery), position; at most one main image per product (conditional unique
    constraint).
- File storage through django-storages: Cloudflare R2 in staging and production (bucket
  credentials from the environment; public product media only, served from our own
  media domain), local filesystem in development. Build public URLs from storage_key and
  MEDIA_BASE_URL. Content-addressed files get long-lived cache headers.
- Admin with inlines for variants and media; platform operator only (ADR-0012).
- import_catalog --store <slug> --csv <file> [--images <dir>] --operator <email>
  [--dry-run]: one row per variant; categories and suppliers must already exist (an
  unknown one rejects the row), collections are created if missing and the dry-run
  report lists every one it would create; designs matched by (supplier,
  supplier_design_name) and numbered in order of first appearance; variants matched by
  SKU; validates every row first, then writes all or nothing; never deactivates rows
  missing from the file; images optional, deduplicated by content hash. Ship a template
  spreadsheet for the CSV.
- set_prices --store <slug> --category <slug> [--option-value <code>] --price X
  [--compare-at-price Y | --clear-compare-at-price] [--cost Z] --operator <email>
  [--dry-run]: updates every variant of that category and size, active and inactive, in
  one transaction; the report counts active and inactive variants separately and those
  already at those prices.
- Both commands require an active superuser as --operator and write one admin LogEntry
  per changed variant with old and new values; --dry-run writes nothing.
- Public read-only endpoints, anonymous and store-scoped, filtered by request.store:
  list categories, list collections, list products (filter by category or collection,
  search by product name ignoring case and accents with PostgreSQL unaccent), product
  detail by slug, variant lookup by SKU (for the future QR feature). A product is
  visible when it, its category and at least one variant are active; it may have no
  image yet. Products are listed newest first, or in the collection's order when
  filtered by collection. Never expose cost, the supplier or the supplier design name.
  Enabling unaccent needs a database role allowed to run CREATE EXTENSION; production
  (Phase 6a) must grant it.
- API tests proving a product from one store never appears in the other.
```

**Done when:** the real catalog is loaded with `import_catalog` and the API returns it only for `home` (images come in Phase 4b).

---

## Phase 4b — Catalog photos

```
Phase 4b of commerce-platform. Read AGENTS.md, GLOSSARY.md, ADR-0026, ADR-0027 and ADR-0028.

Goal: staff turn one or more phone photos of products into catalog images.

- New clean-architecture module apps/photos: Photo submission state machine, idempotency,
  quad and crop validation, Authorizer calls. It never writes catalog models; it creates
  Media and product images through the catalog service seam.
- Private original storage (R2 in staging and production, RustFS in local and level 2) and
  a MediaUploader port. API multipart now; presigned direct-to-R2 uploads are deferred to
  the video phase.
- Upload normalizes the file: HEIC decoded with pillow-heif, EXIF orientation applied,
  metadata stripped, JPEG. It enforces 25 MB and 50 MP, stores the original in the
  private bucket and generates one downscaled private preview served by an authorized
  endpoint.
- Staff endpoints guarded by catalog.manage through the Authorizer: upload with an
  Idempotency-Key, submission status and preview, apply, retry, redo and discard.
- Celery processing: rectangle photos are straightened from four staff-tapped corners
  and cropped to the photographed size's ratio; rectangle categories without dimensions
  keep the quad's ratio; contour products use a shared draggable crop frame and are
  always 4:5, whatever the photographed size; group photos are always 4:5 and link one Media as a
  gallery image to many products.
- No ML in Phase 4b: no background removal. Light correction is deterministic gray-world
  white balance with capped gains and a small autocontrast cutoff, staff can switch it
  off, and pipeline_version records the result. Renditions are 320/800 WebP with keys
  derived from the Media storage key.
- ProductMedia gains is_active; one active main per product; (product, media) unique;
  links are deactivated, reactivated and upserted without losing position; product
  readers return active links only.
- Quetzal shell: sign-in behind the BFF session (ADR-0027), store in the URL,
  permission-driven menu, light/dark/system theme and Store.accent_color;
  GET /api/v1/me/; packages/api-client generated with orval.
- Prerequisite (human pull request): web/console/scripts/check.sh, the factory running
  the check of every area a ticket touches, the level-2 E2E job, and the sudoers entry.
```

**Done when:** a staff member photographs a blanket on their phone, approves it and it joins that product's carousel (the first image is the cover, ADR-0030), and an approved group photo is linked to several products. Video is Phase 4d.

---

## Phase 6a — Deployment

Runs right after Phase 4b. It was split out of Phase 6 so staff load products and photos
straight into production instead of a local database.

```
Phase 6a of commerce-platform. Read AGENTS.md, GLOSSARY.md, ADR-0020 and ADR-0028.

Goal: run the API, the worker, the beat and Quetzal in staging and production.

- backend/Dockerfile (Python 3.12 slim, gunicorn), with migrate run before the app starts.
- docker-compose.prod.yml with api, worker, beat (same image, different commands),
  postgres and redis. Without beat the Phase 4b sweep of stuck photo submissions never runs.
- Quetzal served over HTTPS: the browser camera and scanner need a secure context.
- q.berlekgroup.com points to the platform, which redirects each label link
  /<store>/<SKU> to that variant's product page (ADR-0035). An unknown store or SKU gets a
  plain not-found page.
- GitHub Actions on merge to main: tests, build the image, push to GHCR, call the
  Dokploy API to deploy to staging. A version tag deploys to production.
- Two environments with separate databases, separate R2 buckets (public and private) and
  separate credentials.
- Document in docs/deployment.md: server hardening checklist, Dokploy setup, database
  backups to external S3-compatible storage, domain and SSL.
- Basic error tracking and structured logging from day one; manage.py check --deploy in
  CI with a production configuration.
- One-time sample load: production starts empty. The five stores and the owner are
  created, and only a sample of a few products per store is imported with import_catalog,
  to prove the whole path (import, photo and label link); a verification command compares
  what was imported with the sheet (stores, categories, products, variants and SKUs) and
  reports every mismatch. The full catalog is not captured in sheets: it enters through
  the Phase 4c product entry, one product at a time, in one pass (entry, photo, labels). Photos from the local database are not migrated; photos are taken in
  production. The sku,quantity stock sheets are imported in Phase 5, not here.
```

**Done when:** a staff member signs in to Quetzal in production from their phone, the imported sample matches its sheet, and a photo taken there joins the product's carousel.

---

## Phase 4c — Product entry and editing in Quetzal

Runs right after Phase 6a. Today products only enter through import_catalog.

```
Phase 4c of commerce-platform. Read AGENTS.md, GLOSSARY.md, ADR-0024, ADR-0026, ADR-0035,
ADR-0038, ADR-0039 and ADR-0040.

Goal: staff create a product with its variants, its photos and its labels from their
phone, in one pass and without a sheet.

- Staff endpoints guarded by catalog.manage through the Authorizer to create and edit
  products and variants, using the catalog services and rules (catalog is a CRUD module).
- A phone-first Quetzal page: store, category, name, attributes, and the options the
  category defines to build the variants, including a pack's presentation and a mixed
  pack's MIX value, each with its generated SKU. Saving goes straight to the Phase 4b
  photo flow for each variant, then to printing its labels: staff enter how many pieces of
  each variant they hold and get one label per piece with its label link QR code
  (ADR-0035), store, name, variant and SKU, never a price (ADR-0038). A keychain piece
  uses the short link on the 63x22 mm tag; every pack and every 2x1" label uses the normal
  link. Printing goes through the printing module and the local print agent (ADR-0040), a
  203 dpi or better TSPL printer such as the Zendio or the Aiyin; never the browser print
  dialog. Labels can be reprinted from the product page.
- Packs: a pack of one product (half dozen, dozen, or a mixed value of one option) is a
  variant with its own SKU, price and stock (ADR-0039); a pack of different products is a
  Bundle and arrives in Phase 5.
- Visible online: a new product starts hidden from the online store, while already active
  for in-person sales. Staff publish it when they choose, one or several at once; a
  product without a main photo cannot be published. The public API shows only published
  products. The 4c data migration publishes only active products that already have an
  approved cover; every other product, including the Phase 6a sample, stays hidden.
- Editable: name, description, attributes, each variant's price, adding variants, and
  deactivating a variant or a product.
- Never editable: the SKU (it is printed on labels and never changes once created), the
  product's store and its category. A product in the wrong category is deactivated and
  entered again in the right one. Variants are never deleted, only deactivated.
```

**Done when:** from a phone, a staff member creates a product with two variants, photographs each one, prints a keychain tag with the short link and a 2x1 label with the normal link that the scanner and a phone read, corrects a price, and once published the product appears in the public API with its two SKUs.

---

## Phase 4d — Catalog video

Runs in its own track after Phase 4c. The video ships with the storefront: Phase 7 opens
no store to the public without it, and the Phase 7 ticket that shows the video on the
product page is `Blocked by:` the Phase 4d ticket that publishes its URL.

```
Phase 4d of commerce-platform. Read AGENTS.md, GLOSSARY.md and ADR-0028.

Goal: staff add a short product video without changing the callers built in Phase 4b.

- Switch the MediaUploader port to presigned direct-to-R2 uploads, the path ADR-0028
  deferred; keep the API multipart adapter for still photos.
- Validate duration, codec and size; generate the video renditions the public product API
  exposes (the storefront uses them in Phase 7).
- Do not add video fields to the Phase 4b models. The decoding and playback design is
  decided in this phase's /grill-with-docs.
- Quetzal page for uploading the video and playing it back.
```

**Done when:** a short video uploaded from Quetzal plays back in Quetzal, and the public product API returns its URL; the storefront shows it in Phase 7.

---

## Phase 5 — Inventory and orders

```
Phase 5 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: the first clean architecture modules. Use /tdd: every use case starts with a
failing unit test using fake ports.

First ticket: write the order and checkout contract in docs/contracts/ (ADR-0031). Phase 6
and the Phase 7 cart depend on it and start as soon as it is written.

apps/inventory
- domain: StockLevel and movement rules, OutOfStock exception.
- application: ReserveStock, ReleaseStock, AdjustStock (requires inventory.adjust).
- infrastructure: Location (store, name, is_active), StockItem (variant, location,
  quantity, unique variant+location) and InventoryMovement (variant, location,
  quantity +/-, reason: purchase, sale, return, adjustment, transfer; order nullable;
  note; created_at). Each store starts with exactly one location; inventory is per
  store, but stock is always addressed by location so a shared location can be added
  later as a data change. A transfer between stores is an outbound and an inbound
  movement with reason=transfer. Reservation must lock the row (select_for_update)
  to avoid overselling under concurrency.
- Squishies and keychain packs sell both sealed and as loose pieces: separate variants,
  each with its own SKU and stock. Add an "Open box" stock movement that converts one
  sealed pack into N loose pieces (outbound 1 pack, inbound N pieces) as one recorded
  operation with its reason, so stock never drifts. A mixed pack distributes its pieces
  across the variants of the mixed option.
- Exposed to other modules through a StockService port.

apps/orders
- domain: Order and OrderItem entities, status transitions (pending, paid, shipped,
  delivered, cancelled, refunded) with InvalidTransition, total calculation.
- application: PlaceOrder (reserves stock through StockService, snapshots sku, name,
  unit_price and unit_cost into each item, computes totals), CancelOrder (releases stock).
- infrastructure: Order (UUID id, human number like AN-000123 per store, store, customer,
  channel: web, app, tiktok, marketplace, whatsapp, in_person; external_id unique per channel when present,
  status, currency MXN, subtotal, discount_total, shipping_total, tax_total, total,
  shipping_address JSON, placed_at) and OrderItem, with DjangoOrderRepository.
- interfaces: POST /api/v1/orders/ (customer), GET own orders, staff endpoints for
  status changes guarded by the Authorizer.
- PlaceOrder runs in one database transaction: all or nothing.
- Volume pricing per variant: price tiers by quantity (for example 1, 6 and 12 pieces),
  with a minimum margin per piece checked against the variant's cost and each channel's
  commission. Wholesale is sold mainly through direct channels (the WhatsApp sales agent,
  ROADMAP Phase 10); retail through TikTok Shop and the storefront.
- Selling packs is part of this phase. A pack of one product is a variant of that product
  with the presentation option and, when it mixes values of one option, the MIX value
  (ADR-0039); it has its own SKU, price and stock, and opening it is an Open box movement.
  A pack that mixes different products (the starter kit, a box of keychains from several
  series, the squishy sets) is a Bundle: staff create it by hand with Bundle and
  BundleItem. A fixed bundle always has the same components; an assorted bundle draws N
  pieces from a pool of different products (a collection) with optional rules such as a
  maximum per variant; it is sellable when the pool has enough stock under those rules. At
  order time the system picks the mix highest stock first, reserves and decrements each
  chosen variant, and the order lists the exact pieces to pack (for example 4 Tanjiro,
  5 Nezuko and 3 Zenitsu). A dozen of mixed Demon Slayer characters or 12 Spider-Man
  keychains mixing blue and red are MIX variants of one product, not Bundles.
- Map OutOfStock and InvalidTransition to 409 in the domain exception handler.

Analytics readiness (issue #1, analytics): later reports read orders directly, so from
this phase on:
- Every order records its sales channel (storefront, WhatsApp, TikTok Shop, in person).
- Every order item snapshots price, cost and product data at sale time; reports never
  join back to the current catalog for them.
- Every business row has created_at in UTC; reports group by the store's timezone.
- TikTok Shop orders (Phase 8) are stored as our own orders, so analytics reads one
  source.

Sales channel: every order records its channel: storefront (web or app), in person
(in_person, the shop counter of Phase 5c), TikTok Shop, a marketplace or WhatsApp.

Sell only what is in stock: until Phase 5b, every variant is sold from stock, and an
out-of-stock variant shows as sold out and cannot be bought. Selling a made-to-order
variant with zero stock arrives with Phase 5b, which turns it into a supplier purchase.

Opening stock: until this phase, stock counts live in one sku,quantity sheet per store.
Import each sheet once as the opening stock of the store's location, with a stock
movement per SKU, report the SKUs it cannot match, and then the sheets are retired.

Open for the grilling (issue #1): the supplier's availability per variant, and
Store.timezone.

When finished, propose a project skill `new-domain-module` in .claude/skills/ based on
how apps/orders was built (use /writing-for-agents).
```

**Done when:** placing an order reduces stock atomically, ordering more than available of a variant returns 409, a store's stock sheet is imported as its opening stock, and the unit tests run without a database.

---

## Phase 5c — In-store selling

Runs in parallel with Phases 6 and 6b, as soon as Phase 5 exists.

```
Phase 5c of commerce-platform. Read AGENTS.md, GLOSSARY.md and the order and checkout
contract in docs/contracts/.

Goal: sell at the shop counter and keep stock with the same system as the online stores.

- In-person sale in Quetzal: scan the product label's QR code with a USB scanner (Quetzal
  takes the SKU from the label link, ADR-0035, and also accepts a bare SKU) and each piece adds to
  the sale, like a supermarket till. Quetzal shows the total; staff type how much the
  customer paid and Quetzal shows the change. Charging records an order with channel
  in_person and a cash payment (cash only; Quetzal connects to no card terminal),
  decrements stock through the orders and inventory modules, and prints the sales receipt.
- Sales receipt on the receipt printer (OFICHIDO, 58 mm roll): store, date, items, total,
  amount paid and change. Printed with the local print agent (receipt role, ESC/POS), not
  the browser print dialog. Before building the sale, print a test receipt to confirm the
  roll width and that it reads well.
- Stock count: scan with the USB scanner or the phone camera in the browser and record the
  count as an adjustment stock movement with its reason.
- Price lookup: scan a SKU and see its price and stock.
- Batch labels: staff upload a sku,quantity sheet and get one label per piece, in the
  same format as Phase 4c labels (printing per product already ships in Phase 4c). It
  replaces the script used today for the opening inventory.
- At the end of the phase, a "today's sales by channel" endpoint for the dashboards (a
  TRMNL e-ink display reads it later, outside the phases).
```

**Done when:** an in-person sale reduces stock, is stored as an order with channel in_person and prints its receipt, and a label printed from Quetzal scans back to its variant.

---

## Phase 5b — Purchasing and restocking

```
Phase 5b of commerce-platform. Read AGENTS.md, GLOSSARY.md and issue #1 (purchasing and
restocking).

Goal: buy from suppliers on a weekly restock cycle without losing track of what was sold
before it was in stock.
- A module with business rules (clean architecture): purchase list (sold-but-not-in-stock
  variants and items added by hand), purchase orders (draft, sent, partially received,
  received, cancelled), receipts that create inbound stock movements for what arrived.
- A supplier's weekly restock schedule, closed days and extra visits; order cutoff and
  the promised date computed in the store's timezone.
- A scheduled task that drafts the purchase order the day before each restock; restock
  suggestions from recent sales.
- Customer orders waiting for an item that did not arrive are flagged.
- Selling a made-to-order variant with zero stock arrives with this phase; until now
  every store sold only from stock.
- Each store has a placeholder supplier named "Por definir" for designs whose supplier is
  not known yet. This phase must handle those designs; how is decided in its
  /grill-with-docs.
```

Runs after Phase 8.

**Done when:** a sale of an out-of-stock variant appears on the purchase list, goes into a purchase order, and a partial receipt adds the received quantity to stock.

---

## Phase 6 — Payments

Runs in the backend track after Phase 5, and can start as soon as Phase 5 writes the
order and checkout contract. Deployment moved to Phase 6a.

```
Phase 6 of commerce-platform. Read AGENTS.md, GLOSSARY.md, ADR-0020, ADR-0034 and the
order and checkout contract in docs/contracts/.

Goal: take real payments online.

apps/payments (clean architecture)
- A PaymentGateway port with a Mercado Pago implementation (cards and OXXO).
- Payment: order, provider name, external reference (the provider's id), amount, status,
  timestamps. The domain uses our own terms and never Mercado Pago identifiers or formats;
  the adapter maps them (ADR-0034).
- Which payment provider a store uses is a per-store setting, so replacing Mercado Pago
  means adding an adapter behind PaymentGateway, not changing orders or checkout. Today every
  store uses the same Mercado Pago account, stored as each store's integration
  credential (ADR-0020), with test mode in staging.
- Use cases: CreatePayment (returns what the frontend needs to start checkout) and
  HandlePaymentWebhook (verifies the signature, is idempotent by the external reference,
  moves the order to paid through the orders module, never by writing Order directly).
- Celery: a task that sends the order confirmation email.
```

**Done when:** a test payment in staging marks the order as paid and sends the email.
**Also start now:** the Meta and TikTok developer app reviews needed in Phase 9.

---

## Phase 6b — Shipping

```
Phase 6b of commerce-platform. Read AGENTS.md, GLOSSARY.md, ADR-0020, ADR-0034 and issue #1
(shipping).

Goal: quote and ship every non-TikTok order through Envíosperros.
- apps/shipping, a clean architecture module like apps/payments.
- Its domain uses our own terms (shipping quote, shipment, carrier, shipping label) and
  never Envíosperros identifiers or formats: the adapter maps them, and a shipment keeps
  the provider's id only as an external reference, with the provider name (ADR-0034).
- A ShippingProvider port with an Envíosperros implementation (API v3: rates, labels,
  label download, pickup); staging only in development and tests.
- Which shipping provider a store uses is a per-store setting, so replacing Envíosperros
  means adding an adapter behind ShippingProvider, not changing orders or checkout. Today
  every store uses the same Envíosperros account, stored as each store's integration
  credential (ADR-0020).
- The sales channel decides the carrier: TikTok Shop orders ship with TikTok's
  logistics; every other order through Envíosperros.
- A per-shipment drop-off surcharge, a per-store setting (10 MXN for home today), added
  to the quote shown to the customer, never to a variant's cost.
- Variant weight and package dimensions become required to quote.
- The 4x6" shipping label prints from Quetzal with the local print agent (shipping-label
  role, TSPL) on the Phase 5c label printer, with a 4x6" roll.
```

**Done when:** a staging order gets a quote, a label is created and downloaded, and the price shown includes the surcharge.

---

## Phase 7 — Storefront and the five stores

Runs in its own track from Phase 4c. Everything that only reads the catalog starts now;
the cart, checkout and confirmation are `Blocked by:` the Phase 5 order and checkout
contract and Phase 6; the product-page video is `Blocked by:` Phase 4d.

```
Phase 7 of commerce-platform. Read AGENTS.md, GLOSSARY.md, ADR-0024, ADR-0027 and
ADR-0033.

Goal: the five stores, home, kawaii, llaveros, anime and pamika, live at their own domains.
- packages/api-client: TypeScript client generated from /api/v1/schema/, regenerated by
  a script; the storefront uses it (the mobile app generates its own Kotlin client,
  ADR-0029).
- web/storefront/: one Next.js app with TypeScript and the App Router for every store. It
  resolves the store and its theme from the request domain and sends it as X-Store. Each
  store has its own domain and theme, no new app.
- Start with everything that only reads the catalog, using the public catalog API: home,
  category listing, product detail (variants by their options), search, collections and
  per-store themes.
- Then, once the order and checkout contract (Phase 5) and Phase 6 exist: cart, checkout
  with Mercado Pago, order confirmation, customer login and order history. Out-of-stock
  variants show as sold out and cannot be added to the cart.
- Product detail shows the public video URL returned by the API since Phase 4d, with
  playback controls and a poster image.
- Product labels already carry a fixed label link, in its normal form
  https://q.berlekgroup.com/<store>/<SKU> or, on the keychain tag, its short form
  https://q.berlekgroup.com/c/<code> (ADR-0035), which the platform redirects to the
  product page. Decide the public product page URL here; it can change later, because
  labels never encode it. An unpublished product's target stays the store's WhatsApp,
  never a 404.
- Each store opens to the public when it is ready: its catalog loaded, its own photos
  (only home has supplier images, ADR-0033; kawaii, llaveros, anime and pamika need our
  own photo of every variant), and the Phase 5 features its products need (Open box for
  the squishies in pamika, mixed packs (MIX) for the keychain dozens in llaveros). The other
  stores never wait for it.
- Product lines: stores are split by audience into five: `anime` (anime merchandise:
  caps, t-shirts and other anime products), `kawaii` (kawaii stationery: BTS holders,
  lomo cards, notebooks, stickers and pens; K-pop merchandise, snacks and blankets),
  `pamika` (toys, slimes and squishies), `llaveros` (keychains of every
  kind: kawaii, anime, superheroes and animals; retail and wholesale for resellers) and
  `home` (blankets). Keychains go to `llaveros`, not `kawaii`. Bags and backpacks go to
  `anime` or `kawaii` by design. A new store only when a line has a different buyer.
  Stores are data (create_store) and categories are data (ADR-0024).
- Campaign segmentation inside `llaveros` uses collections (`Kawaii`, `Anime`,
  `Superheroes`, `Animals`, `Wholesale/Starter kit`), not more stores. A keychain may
  later also be listed in `kawaii` or `anime` as a separate product with its own allocated
  stock; start without it. Products never move between stores, so every line is placed in
  its final store from the start.
- Keychains category (data, not code): one product per series (for example "Llavero Demon
  Slayer"), with a required "Personaje" option (one variant per character or pose, each
  with its own SKU, stock and photo) and an optional "Color" option only when a character
  comes in several colors (for example Spider-Man blue and red). Never use "Color" to mean
  the character: it breaks storefront filters, catalog feeds and agent-written copy. Size
  and material are category attributes, the same for every variant.
- The same blanket design is sold in home and kawaii as two products with separate stock;
  stock is bought for each store.
- The categories of kawaii, llaveros, anime and pamika are created as data by a script outside the
  repository. Color, paper size, pieces, presentation (sealed box or loose piece) and
  clothing size are options, so each combination is a variant with its own SKU and stock;
  everything else is an attribute. Designs use their real suppliers (Beka, Altos, Adeko,
  Arcade Store, ...) or the store's placeholder supplier "Por definir".
- Product and category pages rendered on the server for SEO, with metadata, Open Graph
  and a sitemap. Images through next/image; zoom only on images at least 1,200 px wide
  (ADR-0033).
- Mobile-first layout: most buyers arrive from TikTok and Instagram on their phones.
- Deployed on Vercel with a preview per pull request; CI runs lint, type check and build.
- Product analytics (issue #1, analytics): storefront events (views, cart, funnel,
  traffic sources) go to a dedicated tool such as PostHog, never into our PostgreSQL,
  because event volume grows fast. Business analytics stays in PostgreSQL.
- Launches, after the stores open: new products are entered hidden and released together
  as a launch with a date and time (for example when a live starts): at that time they are
  all published, shown in their store's new-arrivals section and, with the Phase 9
  agents, announced on Instagram. Until then, staff publish several at once from Phase 4c.
```

**Done when:** each of the five stores is open at its own domain and someone has bought from it.

---

## Phase 8 — Sales channels

```
Phase 8 of commerce-platform. Read AGENTS.md, GLOSSARY.md and ADR-0020.

Goal: the external sales channels. The stores opened in Phase 7; this phase only adds
channels.
- Each store has its own social and TikTok Shop accounts, stored as per-store integration
  credentials (ADR-0020).
- apps/integrations:
  - TikTok Shop: a Celery Beat task that imports TikTok orders as Order with
    channel=tiktok (idempotent by external_id) and pushes stock levels to TikTok.
    Wrap the TikTok API behind a port so it can be faked in tests.
  - Catalog feed endpoints per store for Meta and TikTok catalogs.
  - A collection's catalog PDF generated from its products.
  - Server-side conversion events (Meta Conversions API, TikTok Events API) sent by Celery
    when an order is paid.
- Storefront pixels per store; UTM parameters stored on the order.
- Analytics readiness (issue #1, analytics), as in Phase 5: every order records its
  sales channel (storefront, WhatsApp, TikTok Shop, in person); every order item
  snapshots price, cost and product data at sale time; every business row has
  created_at in UTC and reports use the store's timezone; TikTok Shop orders are stored
  as our own orders, so analytics reads one source.
```

**Done when:** a sale on TikTok Shop reduces stock in the platform and appears as an order.

---

## Phase 9 — Social media agents

```
Phase 9 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: scheduled, validated and approved social media posts.
- apps/social: SocialAccount (credentials read through the CredentialStore port,
  ADR-0020; never a token on the model),
  PostingSchedule, Post (status machine: planned, generating, validating, needs_review,
  approved, rejected, publishing, published, failed), PostTarget (one per account,
  external_post_id prevents double publishing), PostMedia, PostMetrics.
- apps/agents (clean architecture):
  - An LLMClient port with Claude and DeepSeek implementations.
  - Versioned prompt templates in code (PROMPT_VERSION), filled with product data,
    store tone and per-platform rules. No agent writes prompts for another agent.
  - Generator use case: one caption per platform.
  - Validator use case: code checks first (length per platform, hashtag count, price
    matches the database, no licensed franchise or character names), then an LLM judge
    for tone. Returns a ValidationResult with each check.
  - Every LLM call recorded in AgentRun (model, prompt_version, tokens, latency, status).
  - Video script use case: recommends product bundles and writes recording scripts
    (shots, duration, hook, on-screen text) in the style of the reference videos. The
  staff records the videos and uploads them through Quetzal (Phase 4d); there is no
  AI-generated video. Selling packs is already part of Phase 5: same-product packs
  (including MIX) are variants, cross-product packs are Bundle and BundleItem; here the
  agents only recommend them. The pack recommendation logic is shared with Phase 12
  (suggested packs); design it once.
  - Bundle recommendations learn at the series, collection and category level, not per
    SKU, so they stay valid when models change; a new variant inherits its series' history
    (cold start).
  - Recommendations only use what is in stock now; inactive or out-of-stock variants are
    never proposed.
  - New characters are loaded as variants of their series product, so MIX packs and
    assorted Bundles (defined by a pool) include them automatically and drop exhausted
    ones without editing the bundle.
  - The agent flags fixed bundles whose components are out of stock or inactive, so staff
    can update them.
- Celery Beat creates posts from schedules; rejected posts regenerate at most twice,
  then go to needs_review. Add a social.propose_post permission for content_editor
  (a new data migration, ADR-0021); approval requires social.approve_post, so posts
  proposed by content_editor need approval from owner or store_admin.
  Open question for the grilling: should a per-person four-eyes rule also apply
  (nobody approves a post they proposed), and what happens in a store with a
  single owner?
- Publishers for Meta Graph API and TikTok Content Posting API behind ports.
- @social designs: per-store templates (brand kit: colors, logo, mascot, typography) in
  fixed formats (1080x1080, 1080x1350, 1080x1920, 1200x630). They use the product's
  approved photo (ADR-0030) from an allowed source (ADR-0033); a design may change the
  background and decoration but never alters the product (a new requirement that becomes
  an ADR in the Phase 9 grilling). Staff edit the text before approving and download
  the PNG. No free-form Canva-style editor.
- evals/: dataset, graders (code and model based) and a runner; a GitHub Actions job runs
  it when prompts change and fails below the threshold.
```

**Done when:** a post is generated, passes validation, you approve it and it appears on Instagram.

---

## Phase 10 — WhatsApp sales

```
Phase 10 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: answer and close sales over WhatsApp without losing customers to waiting.
- apps/conversations: Customer, consents, Conversation, Message and handoff to a human.
- WhatsApp adapter: signed webhook, message sending, approved templates.
- @ventas agent: searches products, checks stock, builds the cart, creates the payment link
  and hands off to a human; one turn at a time per conversation, grouping messages that
  arrive in a burst.
- Order.conversation_id, and metrics for cost per conversation and handoff rate.
- Known and new customers: the agent recognizes a customer who already bought by her
  WhatsApp number and works with what the store already knows about her (shipping
  addresses, past orders, staff notes) without asking again; a new customer is welcomed,
  asked only for what is needed and registered. What the agent remembers lives in Customer
  and her orders, not in the conversation, and follows her consents.
- Conversation board in Quetzal, per store, with the columns Nuevo → Cotizado → Apartado →
  Pagado → Entregado. Cards move on their own from system events: first message or QR
  scan, quote or payment link sent, deposit, payment confirmed by the provider, and
  delivery. Each card shows name, interest, amount, source channel, tags (reventa,
  mayoreo, regalo, VIP) and history. Board and table views, with a count and total per
  column. It replaces the handoff inbox as the main view; the Teams notice stays.
- Rich messages instead of paragraphs: a product card with its approved photo, and a quote
  with a breakdown (products, shipping, total) and the payment link.
```

**Done when:** a customer asks over WhatsApp, gets correct information, pays with the link and the order shows up as a sale of that conversation.

---

## Phase 11 — Customer follow-up

```
Phase 11 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: recover sales left halfway, without bothering anyone.
- Rules in code: no reply, abandoned cart, after-sale.
- @seguimiento agent that drafts on top of templates.
- Frequency limit per customer; immediate opt-out on "don't write to me".
- Handoff to @ventas when the customer replies with purchase intent.
- WhatsApp campaigns with templates approved by Meta, sent only to customers with
  marketing consent; metrics per campaign: sent, bought and sales.
```

**Done when:** an abandoned cart gets a template follow-up and, if the customer replies, the conversation moves to sales.

---

## Phase 12 — Bundle suggestions

```
Phase 12 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: raise the average ticket by recommending combinations that already sell together.
- Basket analysis over OrderItem (frequent pairs, margin, stock).
- `@paquetes` agent that names and describes packs and proposes drafts for approval: a MIX
  pack variant is entered in the catalog, and a Bundle is created with the Bundle and
  BundleItem that already exist from Phase 5. This phase only recommends packs; selling packs
  (MIX variants and Bundles) belongs to Phase 5. Pack recommendation is shared with Phase 9
  (video scripts) and designed once. Examples: a MIX dozen of keychains or 12 Spider-Man
  keychains mixing the blue and red colors (a MIX variant), and a starter kit of different
  products (a Bundle).
- Recommendations learn at the series, collection and category level, not per SKU, so they
  stay valid when models change; a new variant inherits its series' history (cold start).
- Recommendations only use what is in stock now; inactive or out-of-stock variants are never
  proposed.
- New characters are loaded as variants of their series product, so MIX packs and assorted
  Bundles (defined by a pool) include them automatically and drop exhausted ones without
  editing the bundle.
- The agent flags fixed bundles whose components are out of stock or inactive, so staff can
  update them.
```

**Done when:** the weekly suggestion proposes a bundle, you approve it and it can be sold through the Phase 5 flow.
**Requirement:** at least a few months of sales history.

---

## Phase 13 — Observability and hardening

```
Phase 13 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: see what the system does and make it harder to break.
- OpenTelemetry for Django, Celery and the LLM clients, exported to a collector with
  Prometheus and Grafana. Dashboards: requests, errors, latency, orders per store,
  LLM tokens and cost per agent and prompt version.
- Throttling on public and auth endpoints.
- Security review: settings for production, CORS, headers, secrets handling, dependency
  audit, admin access restricted.
- Restore test: restore a database backup into staging and verify it works.
```

**Done when:** the dashboards show real traffic and a backup has been restored successfully.

---

## Phase 14 — Mobile app

```
Phase 14 of commerce-platform. Read AGENTS.md and GLOSSARY.md.

Goal: a customer app for every store.
- mobile/: Kotlin Multiplatform with Compose Multiplatform and Material 3, one
  codebase for Android and iOS (ADR-0029). Each store's color scheme is generated
  from its accent_color as the seed color. A Kotlin client is generated from
  packages/api-client/openapi.json; the TypeScript packages/api-client is not used.
- QR scanning: product labels carry the label link in its normal or short form
  (https://q.berlekgroup.com/<store>/<SKU> or https://q.berlekgroup.com/c/<code>,
  ADR-0035). Universal links (iOS) and app links (Android) on that host open the product
  in the app when installed and on the web otherwise. Prices are always fetched live.
- Favorites: Favorite model (user, product, unique) in the backend, endpoints to add,
  remove and list; visible on web and mobile.
- Login with JWT, tokens in secure storage.
- A Gradle build for mobile/ in CI; Google Play and App Store releases on a version
  tag.
```

**Done when:** scanning a product label opens it in the app with its current price.
