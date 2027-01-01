---
status: accepted
---

# Chirgo Store is our one store, and the brands it sells are sections inside it

Our business moves from five stores (`anime`, `kawaii`, `llaveros`, `pamika`, `home`) to one store,
**Chirgo Store** (slug `chirgo`), the brand with Timmy, the kitten, as its mascot. The other brands become
**sections** inside it: Kawaii (`kawaii`, stationery), Kitsune (`kitsune`, anime), Charmy (`charmy`,
keychains and plush), Abrigadita (`abrigadita`, home) and Pamika (`pamika`, toys); later lines such
as women's clothing and underwear will be sections too. The customer sees one store with one cart,
one order list, one inventory and one WhatsApp number, while each section keeps its own brand.

## What a section is

- A section sits between Store and Category. It carries identity only: name, slug, logo, colors and
  its own TikTok and Instagram accounts. It has no WhatsApp number of its own.
- Each category belongs to exactly one section, and a product gets its section through its
  category. A product is never duplicated: a collection may list its products in another section
  without duplicating the product or its stock.
- A section's brand appears only on its own page, its logo and its social accounts. The storefront
  shell (header, cart, checkout, footer) and Quetzal always carry Chirgo Store's brand; Quetzal has
  one palette, `chirgo`.
- Sections are data, like stores: the initial load creates them from Chirgo's catalog definition,
  new sections are added later without code, and a section is deactivated, never deleted. An
  inactive or empty section is hidden from the storefront and its page returns not found.
- A product never changes its category (AGENTS.md rule). A category may move between
  sections, and its products follow it to the new section.

## What is store-wide

- One cart, one order list, one inventory, one WhatsApp number and one conversation inbox for all
  sections.
- The WhatsApp assistant has one number and one conversation board for the whole store. Timmy,
  the kitten, is the store mascot and answers every conversation; the prefilled "Hola, vengo de
  <section>" message from a section's button only tells him what the customer is looking for.
  Each section has one of his friends as a section character that appears on its page but never
  answers (ADR-0041 amendment of 2027-01-01). It is not a separate channel or agent.
- Category `sku_code` values are unique across Chirgo Store, not only within each former brand.

## Labels and storefront URLs

- A product label carries Chirgo Store's brand, never a section's, and its QR keeps the format
  `https://q.berlekgroup.com/chirgo/<SKU>` (ADR-0035 amendment). The short form
  `/c/<code>` is untouched. `kawaii`, `anime`, `llaveros`, `home` and `pamika` stay forever as
  label-link aliases so labels printed with the old store slugs keep resolving.
- The QR redirects to the product page `/chirgo/p/<product-slug>`, not to a WhatsApp page, once the
  storefront opens; an unpublished product still falls back to Chirgo's WhatsApp. The section is a
  breadcrumb on that page, never part of its URL.
- The storefront opens with `/chirgo` (Chirgo's home listing all sections), `/chirgo/<section-slug>`
  for a section (the link in that section's TikTok and Instagram bios) and `/chirgo/p/<slug>` for a
  product.

## Orders and reports

- An in-person sale may mix pieces from several sections in one order, one cash payment and one
  receipt headed Chirgo Store; the receipt does not print sections.
- Every order item keeps a copy of the section it had at the time of sale, like its name, SKU and
  price, so moving a category to another section never rewrites history.
- A section sales report breaks down amount and piece count by section, by channel or both, for a
  day, week, month or year. It counts only paid orders in the period of their payment date;
  layaways and quotes do not count. Amount is what was actually charged per line after discounts
  and minus refunds; returns subtract their pieces and amount. All channels count, in MXN with
  IVA included, with periods in the store's timezone (`America/Mexico_City` by default) and weeks
  from Monday to Sunday.

## Consequences

- ADR-0002, ADR-0003 and ADR-0012 still hold for the platform: stores remain data and nothing is
  added above Store, because a section lives inside a store. Quetzal keeps its per-store palette
  map for the SaaS, with `chirgo` as its only entry today (#370).
- Production starts empty, so there is no data migration: the initial load (#265) creates `chirgo`,
  its five sections, and one catalog definition whose categories carry their section and unique
  SKU codes.
- The business model evolves in stages: (1) one store with sections and one cart, which is this
  decision; (2) wholesale "socia" pricing and a seasonal PDF catalog; (3) a store or link per
  socia and points. Nothing here blocks them: sections group categories for a catalog or price
  list, and a socia and her points hang from the store's Customer. Sales made through a socia will
  later appear as one more sales channel in the report.
- Customers are one per person in Chirgo Store, and the mixed-store counter sale (#318) closes as
  obsolete.

## Considered Options

- Building sections from existing collections: rejected. A collection is optional and may cut
  across categories, cannot carry brand identity or social accounts, and cannot guarantee every
  product has exactly one section.
- Keeping five stores with Chirgo Store as a common face in the storefront: rejected. It keeps five
  carts, five inventories, five order lists and five WhatsApp numbers, which is what the change is
  meant to end.
- Adding an umbrella Store above the five: rejected. It introduces the level above Store that
  ADR-0012 defers for the SaaS, and still splits inventory and orders.
