# Labels contracts

The contracts of the labels feature, as merged code implements them (ADR-0031). Each
heading is a contract id for a ticket's **Contracts** section. A pull request that changes
one updates this file and every consumer in the same pull request.

## labels.label-redirect

**Owner:** #251 (Phase 6a label redirect route)

| | |
|---|---|
| Route | `GET /<store>/<SKU>` at the site root, not under `/api/v1/`, with an optional trailing slash; the reserved `admin`, `api`, `c`, `media` and `static` names are never store slugs, with or without a trailing slash. When `LABEL_HOST` is set, only that host serves label links (matching ignores case and port); a collected static file is served from the app on every host, every other path on it gets the friendly 404 page, and any other host never answers a label link; when empty there is no host restriction. The short form is `labels.short-link` |
| Store | The path segment is the store slug, matched in any case; only an active store answers |
| SKU | The last path segment is the variant SKU, matched ignoring case |
| Visible variant | The variant, its product and its category must be active, and the variant must belong to the store in the path |
| Target template (Phase 6a) | `https://wa.me/<number>?text=<encoded text>` |
| Text | `Hola <store name>, me interesa <SKU>`, with the stored SKU and the whole text URL-encoded |
| Number source | `Store.whatsapp_number` when set; otherwise the shared `LABEL_WHATSAPP_NUMBER` setting, which must be empty or a valid number (a malformed value stops the boot) |
| Success | `302` to the WhatsApp URL |
| Unknown or inactive store, SKU, product or category | `404` with the friendly HTML page |
| Any other root path outside the reserved names | `404` with the friendly HTML page, without a store |
| Missing number for an otherwise valid label | `404` with the friendly HTML page |
| Other HTTP methods | `405`; `GET` and `HEAD` are accepted |

`RESERVED_ROOT_SEGMENTS` in `apps.shared.domain.store` is the one list of names the
platform owns at the root. The label route's negative lookahead is built from it, and store
slug validation rejects those names in any case, so a reserved name can never be a store
slug and every store's label links reach this route. It includes `c`, so no store can
shadow the short route.

### Not-found page

The page is minimal, always carries `X-Robots-Tag: noindex` and a `robots` meta tag with
`noindex`, and leaks no data:

- It shows the phrase "Producto no disponible".
- An unknown or inactive store shows no store name and no contact link.
- A known active store shows its name and a WhatsApp contact link built from the same
  resolved number, with the text `Hola <store name>`.
- It never shows the requested SKU, another store's data, or whether a SKU exists
  somewhere else.

### Placeholders

- `<store>` is the store slug, which never changes once the store is created.
- `<SKU>` is the variant SKU, which never changes once created (ADR-0035).
- `<number>` is digits only, country code included, as `wa.me` expects them. A store
  number is stored normalized to digits; the shared setting is normalized the same way and
  both follow the same rule (`apps.shared.domain.whatsapp`).
- `<store name>` is the current store name from the database.

## labels.short-link

**Owner:** Phase 4c

The code's field, uniqueness, lifecycle and policy are `catalog.label-code`.

| | |
|---|---|
| Route | `GET /c/<code>` at the site root, not under `/api/v1/`, with an optional trailing slash; the `c` segment is matched in any case (the QR writes the whole link uppercase); `c` is reserved; the same host rules as `labels.label-redirect` |
| Code | Matched ignoring case; the QR writes the whole link in uppercase |
| Store | The code resolves the variant's own store; the path carries no store |
| Visible variant | The same as the normal link: the variant, its product and its category are active. Publication is not required: a piece can be in the shop before its product is published online |
| Target | The same target as the normal link, resolved for the variant's store |
| Success | `302` |
| Unknown code, inactive store, variant, product or category, missing number | `404` with the same friendly page as the normal link; no data leak |
| Other methods | `405`; `GET` and `HEAD` accepted |

Phase 5c checkout accepts both forms: a scanned `/c/<code>` path resolves to the
variant; any other path or bare text is a SKU. The target for an unpublished
product never leads to a 404; see Phase 7 below.

### Phase 7

Phase 7 changes only the target template. A published product's target is the
storefront product page; an unpublished product's target stays the store's
WhatsApp target, so a label printed while a product is hidden online never leads
to a 404. The routes, `GET /<store>/<SKU>` and `GET /c/<code>`, and both label
link forms never change (ADR-0035).
