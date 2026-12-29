---
status: accepted
---

# Product labels encode one fixed label link on a group subdomain, and the platform redirects it

Each piece gets one product label, and its QR code serves both staff and customers, so no second shelf label is printed. The QR code encodes a label link, `https://q.berlekgroup.com/<store>/<SKU>`, where `<store>` is the store's slug and `<SKU>` is the variant's SKU. Staff scan it in Quetzal to sell, count and look up prices: Quetzal takes the SKU from the last path segment and also accepts a bare SKU, so labels printed before this decision keep working. A customer who scans it with a phone camera opens the link, and the platform redirects it to that variant's product page, or opens it in the mobile app through universal links and app links (Phase 14).

The label link uses a subdomain of `berlekgroup.com`, the group domain the operator already owns, never a store's own domain. A store can change its brand or its domain, and a product line can move to another brand, without breaking a single printed label. The store slug is in the path because a SKU is unique only within its store. The link never contains the product page URL, so the storefront can change its page URLs later by changing only the redirect.

## Considered Options

- A product label with the bare SKU plus a separate shelf label with the product URL: rejected. It prints two labels for every product, and the shelf label breaks if the page URL ever changes.
- Each store's own domain, such as `https://<store-domain>/p/<SKU>`: rejected. Every store would need its final domain before the first label is printed, and renaming a brand or moving a line to another brand would break its printed labels.
- A new short domain bought for the group: rejected for now. It gives a slightly smaller QR code, but it costs money and adds a domain to keep; the group subdomain is already owned. If the 63x22 mm keychain tag turns out hard to scan, this is the fallback, and only new labels would use it.

## Consequences

- The label link format never changes once the first label is printed; the label script and Phase 5c print only this format.
- Until Phase 6a, `q.berlekgroup.com` redirects from the `berlekgroup.com` hosting to a temporary page, such as the TikTok Shop or WhatsApp. From Phase 6a it points to the platform, which owns the redirect; an unknown store or SKU gets a plain not-found page.
- Before printing in bulk, a test label on the 63x22 mm keychain tag confirms the QR code scans with both the USB scanner and a phone camera.
- The label link is not the public product URL: Phase 7 chooses the product page URLs freely.

## Amendment (2026-11-26)

From Phase 6a the platform that answers `q.berlekgroup.com` is the Django
backend. `GET /<store>/<SKU>` returns a 302 to a per-store target built from a
template; the Phase 6a target is WhatsApp,
`https://wa.me/<number>?text=<urlencoded text>`, with the text
"Hola <store name>, me interesa <SKU>" and the SKU URL-encoded. A store may set
its own number; otherwise one shared number is used. Unknown or inactive stores
and SKUs get a minimal friendly noindex 404 page with no data leak. Phase 7
changes only the target template to the storefront product page; the label link
format and the route never change.

## Amendment (2026-12-10)

From Phase 4c a product label may encode a second, short form of the label
link, `https://q.berlekgroup.com/c/<code>`, only on the 63x22 mm keychain tag,
where the normal link does not scan. The code is four symbols from a 29-symbol
alphabet (A-Z without O, I, S, B and Z, plus 2-9), unique across every store,
generated the first time a short label is printed for a variant, and never
changed or reused; it is printed, so it behaves like the SKU. The short link is
written entirely in uppercase inside the QR code so the encoder uses
alphanumeric mode and the symbol stays at 25 modules; the route accepts any
letter case. The short link resolves the variant and then does exactly what the
normal link does. The normal link, `/<store>/<SKU>`, stays as it is and remains
the only form on 2x1" and larger labels.

The short form is a short path on the group subdomain, not the new short domain
considered in the original decision. Evidence from the Aiyin printer at 203 dpi
on 9 and 10 December 2026: on the 63x22 mm tag the normal link (33 modules at
0.25 mm) and an uppercased normal link (29 modules at 0.375 mm, over the fold)
did not scan with the USB scanner or a phone camera; a 25-module short link at
0.375 mm with a white margin scanned with both and opened the link. On the 2x1"
label the normal link (33 modules at 0.625 mm) scanned with both.

Phase 5c checkout accepts both forms: a `/c/<code>` path resolves to the
variant, and any other path or bare text is a SKU, exactly as today. The link
resolves an active variant, not only a published one: a piece can be in the shop
before its product is published online. From Phase 7, a published product's
target is its storefront page and an unpublished product's target stays the
store's WhatsApp, so a printed label never leads to a 404.

## Amendment (2026-12-29)

With the move to one store, Chirgo Store (ADR-0042), new labels encode the store
slug `chirgo`: `https://q.berlekgroup.com/chirgo/<SKU>`. The SKU is now unique
across the whole store. The slugs of the retired stores — `kawaii`, `anime`,
`llaveros`, `home` and `pamika` — stay forever as aliases of the label-link
route so any label already printed with them keeps resolving to its product; the
section a product belongs to is not part of the link. The short form
`https://q.berlekgroup.com/c/<code>` is unchanged. The Phase 7 target is the
product page `/chirgo/p/<product-slug>`, and the WhatsApp fallback text names
Chirgo Store; labels themselves carry Chirgo Store's brand, never a section's.
