# commerce-platform

A multi-store commerce platform: one backend serves any number of stores, their
storefront, and the AI agents that sell and publish on their behalf.

## Language

### Stores and rollout

**Store**:
A shop the platform sells through, with its own catalog, inventory, staff and theme. Stores are data, not code. Our own business runs one store, Chirgo Store (slug `chirgo`), which sells through its sections.
_Avoid_: Shop, brand, site, tenant

**Store timezone**:
The IANA time zone a store breaks reporting periods in, `America/Mexico_City` by default.
_Avoid_: Timezone setting, TZ, local time

**Feature flag**:
A per-store switch that turns a feature on for one store without turning it on for the others.
_Avoid_: Toggle, setting

**Store-scoped**:
Said of an endpoint, query or task that acts on exactly one store and needs to know which one; everything else is global.
_Avoid_: Tenant-scoped, multi-tenant

**Integration credential**:
The secret a store uses to act on an external service in its own name, such as its payment or messaging account. It belongs to one store.
_Avoid_: API key, token, secret (as the name of the thing)

**Rollout ring**:
The group of stores a feature is enabled for at a given stage; our own stores are always the first ring.
_Avoid_: Beta group, cohort

**Initial load**:
The one-time act of creating a store, applying its catalog definition and importing its catalog into production before staff take over.
_Avoid_: Seed, bootstrap, migration

### People and access

**User**:
A person's single login account on the platform, identified by an email that is unique across all stores, ignoring case.
_Avoid_: Account, login, profile

**Customer**:
A person who buys from one store; belongs to that store and may exist without a User. One User who buys in two stores is two Customers.
_Avoid_: Client, buyer, shopper

**Staff**:
The Users who hold a store membership in a store.
_Avoid_: Employee, admin, team member

**Platform operator**:
A person who runs the platform itself, above every store, and is not bound to any store membership.
_Avoid_: Superuser (outside code), admin

**Role**:
A named set of permissions from one platform-wide list, held by a staff member in one store. Owner is a role, not a separate kind of person.
_Avoid_: Group, profile

**Permission**:
The right to perform one kind of action, named by a code such as `orders.refund`.
_Avoid_: Privilege, capability, scope

**Store membership**:
The link that makes someone staff of one store, with exactly one role there. An inactive membership grants nothing.
_Avoid_: Assignment, employment

**Quetzal**:
The staff console: the web app where staff of every store do their work, such as catalog photos and orders. Not the Django admin, which only platform operators use.
_Avoid_: Dashboard, backoffice, admin panel

**Accent color**:
The color a store shows in Quetzal so staff can see at a glance which store they are working in. It is store data, not a full theme.
_Avoid_: Brand color, theme

### Catalog

**Product**:
Something one store sells, described once and offered in one or more variants. The same design sold in two stores is two products, with separate stock.
_Avoid_: Item, article, listing

**Published**:
Said of a product the storefront may show. A new product starts unpublished while already active for in-person sales; it cannot be published without a cover.
_Avoid_: Visible online, released, live

**Variant**:
One purchasable version of a product, distinguished from its siblings by its option values and identified by its SKU.
_Avoid_: SKU (as the name of the thing)

**Option**:
A dimension the variants of a product differ on, such as size or color; each variant has one value per option.
_Avoid_: Variation, attribute (for this)

**Attribute**:
A characteristic of a product that its category says it must or may have, such as material or care instructions; it is the same for every variant.
_Avoid_: Property, feature, spec

**SKU**:
The code that identifies a variant within its store, the same whatever its letter case. In Chirgo Store, a category's SKU code is unique across the whole store.
_Avoid_: Barcode, reference

**Section**:
A brand area inside a store, with its own name, slug, logo, colors and social accounts. Its categories and their products belong to it, and a collection may list its products in another section without duplicating them. In our own business every section lives in Chirgo Store, the one store with the single cart, order list, WhatsApp number and inventory: Kawaii (stationery), Kitsune (anime), Charmy (keychains and plush), Abrigadita (home) and Pamika (toys). A section's brand appears only on its own page, its logo and its social accounts, while the storefront shell and Quetzal always carry the store's brand.
_Avoid_: Store, brand (alone), sub-store, department

**Section page**:
The public page at `/chirgo/<section-slug>` where a section shows its brand and its products, and the link its social bios point to.
_Avoid_: Brand page, store page

**Category**:
The type of a product, such as blankets or figure pillows, which defines the attributes and options its products have. It belongs to exactly one section, and every product has exactly one.
_Avoid_: Product type, department

**Design**:
One artwork a store sells, identified by a design number that is never reused, and shared by every product made with it, such as the blanket and the pillow of the same artwork.
_Avoid_: Pattern, print, model

**Collection**:
A hand-picked group of a store's products that cuts across categories, such as a season or a theme; a product may be in several or none.
_Avoid_: Catalog, season, campaign

**Catalog definition**:
The versioned, per-store file that lists the store's categories, with their option and attribute schemas, and its suppliers, from which a store's catalog is set up before its rows are imported.
_Avoid_: Schema file, fixture, seed

**Supplier**:
A business a store buys products from, such as a manufacturer whose designs the store resells.
_Avoid_: Vendor, provider, manufacturer (as the name of the thing)

**Placeholder supplier**:
The supplier named "Por definir" that each store assigns to a design whose real supplier is not known yet.
_Avoid_: Unknown supplier, default supplier

**Product label**:
A sticker on one piece that shows the store, the product's name, its variant and its SKU, with a QR code that encodes its label link. It never shows a price: the price is on the shelf sign and the link. Staff scan it to sell and count; customers scan it to open the product. It carries the store's brand, never a section's.
_Avoid_: Tag, barcode, price tag, shelf label

**Label link**:
The fixed link a product label encodes, in one of two forms: the normal `https://q.berlekgroup.com/<store>/<SKU>`, or the short `https://q.berlekgroup.com/c/<code>` on the 63x22 mm keychain tag. The platform redirects either form to the product. It never changes once printed; the slug of a retired store stays as a permanent alias so its printed labels keep resolving.
_Avoid_: Product URL (that is the page, which may change), QR URL

**Label code**:
The four-symbol code a short label link carries, unique across every store and never reused. It is printed, so it never changes once created.
_Avoid_: Short code, QR code

**Label format**:
The size a category gives its product labels: the 51x25 mm (2x1") standard label or the 63x22 mm keychain tag.
_Avoid_: Label size, template

**Pack**:
A presentation of one product sold as a sealed unit with its own SKU, price and stock, such as a half dozen or a dozen. Opening it turns it into its loose pieces.
_Avoid_: Bundle, package (for this)

**Presentation**:
The option that tells a piece from a pack, with values such as piece, half dozen and dozen; a pack value says how many pieces the pack holds.
_Avoid_: Pack size, format

**Mixed pack**:
A pack that mixes the values of exactly one option of its product, such as colors or characters, and keeps every other option fixed; its pieces are distributed when it is opened. Its value code is MIX.
_Avoid_: Assorted bundle, surtido

**Bundle**:
A sellable pack whose components are different products, such as a starter kit; unlike a pack, it is not a variant of one product.
_Avoid_: Combo, kit (as the name of the thing), mixed pack

**Media**:
A public product image, stored once per store under a content-addressed key and reusable across that store's products.
_Avoid_: Image, asset, attachment

**Private media**:
The normalized original and preview of a photo submission, kept in the private bucket and reachable only through an authorized endpoint, never a public product URL.
_Avoid_: Raw upload, draft image, temp file

**Local object storage**:
The RustFS server that provides the public and private buckets in local development and level 2. Staging and production use R2 instead.
_Avoid_: Dev bucket, local R2

**Product image**:
The link that gives a product, and optionally one of its variants, a Media with a role and a position; a retired link is kept but no longer shown.
_Avoid_: Photo (when meaning the link)

**Carousel**:
A product's active product images in position order, as the storefront shows them. A photo joins it only when staff approve it (ADR-0030).
_Avoid_: Gallery (as the name of the whole set), slider

**Cover**:
The first image of a product's carousel, shown in listings, search and social posts; it holds the `main` role.
_Avoid_: Main photo, thumbnail, hero

**Approve**:
The staff action that adds a ready photo submission to its product's carousel; until then the photo is not published.
_Avoid_: Publish, accept

**Photo submission**:
One staff upload of a phone photo, with its corners or crop, its processing state and the Media it becomes.
_Avoid_: Upload, job, capture

**Group photo**:
One catalog image that shows several products and, once approved for each of them, joins each product's carousel.
_Avoid_: Collage, batch photo

**Rendition**:
A smaller derived version of a Media, generated by the backend for cards and thumbnails.
_Avoid_: Thumbnail (as the name of the thing), derivative

### Inventory

**Location**:
A place where a store keeps stock, such as a warehouse or a shelf at home.
_Avoid_: Warehouse (unless it really is one), site

**Stock item**:
The quantity of one variant at one location.
_Avoid_: Stock (as a number on the variant), inventory record

**Stock movement**:
A recorded change to a stock item's quantity, with its reason.
_Avoid_: Adjustment (unless that is the reason), transaction

**Transfer**:
Moving stock between locations of different stores, recorded as an outbound stock movement in the source store and an inbound one in the destination store.
_Avoid_: Move, shipment

**Reservation**:
Stock held for an order that has not been paid yet, so it cannot be sold twice.
_Avoid_: Hold, lock, allocation

**Open box**:
A stock movement that turns one sealed box or pack into its loose pieces in one recorded operation: one unit out, its pieces in.
_Avoid_: Unpack, split, break down

**Opening stock**:
The stock a store's location starts with, imported once from the store's stock sheet.
_Avoid_: Initial inventory, starting balance

**Stock count**:
Counting the pieces on hand by scanning them, recorded as an adjustment stock movement for each difference.
_Avoid_: Stocktake, audit, inventory (for this)

### Selling

**Order**:
A request to buy one or more variants from one store.
_Avoid_: Purchase, sale, cart

**Order item**:
One line of an order, keeping a copy of the variant's name, SKU, price and section at the time it was ordered, so later changes to the catalog or to a category's section never rewrite history.
_Avoid_: Line, order line

**Section sales report**:
The amount and piece count sold per section, per channel or by both, over a day, week, month or year. It counts only paid orders, in the period of their payment date, at the amount actually charged per line after discounts; refunds and returns are subtracted only in the period in which they happen, with returns subtracting their pieces and amount. Periods break in the store's timezone (America/Mexico_City by default), Monday to Sunday, and group by the section reference each order item kept.
_Avoid_: Section dashboard, brand report

**Storefront**:
The single web application that shows each store to customers, themed for the store resolved from the domain.
_Avoid_: Web store, site, frontend (for this specifically)

**Theme**:
The visual identity a storefront takes on for one store.
_Avoid_: Skin, template

**Sales channel**:
Where an order was placed: the storefront, in person, TikTok Shop, a marketplace or WhatsApp. Every order records its channel.
_Avoid_: Source, platform, origin

**In-person sale**:
An order taken at the shop counter in Quetzal by scanning each piece, paid in cash, with channel in person. A basket may mix pieces from several sections of the store.
_Avoid_: POS sale, local sale, walk-in

**Sales receipt**:
The printed slip a customer gets for an in-person sale, with the items, the total, the amount paid and the change.
_Avoid_: Ticket, invoice, receipt (alone)

### Payments and shipping

**Payment gateway**:
The external service that charges a customer online, such as Mercado Pago, reached through the `PaymentGateway` port.
_Avoid_: Processor, provider (alone)

**Shipping provider**:
The external service that quotes shipments and creates shipping labels, such as Envíosperros, reached through the `ShippingProvider` port.
_Avoid_: Courier (for this), provider (alone)

**External reference**:
The id an external provider gives to something we also record, kept next to the provider's name and never used as our own id.
_Avoid_: Provider id, foreign id

**Shipping quote**:
The price and delivery options a shipping provider offers for one package before it is shipped, including the drop-off surcharge shown to the customer.
_Avoid_: Rate, estimate

**Shipment**:
One package sent for an order, with its carrier, its shipping label and its external reference.
_Avoid_: Delivery, package (as the name of the thing), transfer (that word is taken by inventory)

**Carrier**:
The company that physically moves a shipment, such as one chosen through the shipping provider or TikTok's own logistics.
_Avoid_: Courier, paquetería (in code)

**Shipping label**:
The 4x6" label printed for a shipment, with the carrier's tracking code.
_Avoid_: Guide, waybill, product label (that one goes on a piece)

### Printing

**Print agent**:
The service on the shop computer that takes print jobs from the platform and writes them to a local printer over USB. It connects out to the platform, never the other way around.
_Avoid_: Print server, print bridge

**Print job**:
One request to print one label or receipt, with its copies, its printer role and its rendered bytes.
_Avoid_: Print task, print order

**Printer role**:
The logical printer a print job is for, such as product label, receipt or shipping label; the print agent maps it to a physical printer.
_Avoid_: Printer, device (when meaning the role)

### Agents

**Agent**:
An AI worker the platform runs on behalf of a store, such as the Instagram publishing agent.
_Avoid_: Bot, assistant

**Store mascot**:
The named character with its own personality that a store's sales agent presents itself as; it is a persona of the agent, not a person and not a generic assistant. Chirgo Store's is Timmy, the kitten, who answers every WhatsApp conversation whatever section the customer comes from.
_Avoid_: Avatar, bot persona, character (alone)

**Section character**:
One of Timmy's friends drawn for a section's brand: it appears on the section's page, its empty and error states and its social posts, and never answers a conversation. Kitsune has Kiko (a fox), Charmy has Pistache (a bear cub), Abrigadita has Copito (a penguin) and Pamika has Bolita (a hamster); Kawaii uses Timmy himself.
_Avoid_: Section mascot

**Agent definition**:
What an agent is: its handle, prompt, prompt version, model and allowed tools.
_Avoid_: Agent config, persona

**Handle**:
The name people use to @mention an agent, such as `@social`.
_Avoid_: Username, alias

**Agent run**:
One recorded execution of an agent, with its model, prompt version, tokens, latency and result.
_Avoid_: Job, call, invocation

**Handoff**:
Passing a conversation from an agent to a human, after which the agent stays silent.
_Avoid_: Escalation, transfer (that word is taken by inventory)

### Development

**Contract**:
An agreement more than one ticket or module depends on: a Celery task's name and kwargs, a port signature shared across modules, or an entity state machine. It has one owner and one written source in `docs/contracts/` (ADR-0031).
_Avoid_: Interface (as the name of the thing), API (for internal agreements)
