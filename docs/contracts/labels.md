# Labels contracts

The contracts of the labels feature, as merged code implements them (ADR-0031). Each
heading is a contract id for a ticket's **Contracts** section. A pull request that changes
one updates this file and every consumer in the same pull request.

## labels.label-redirect

**Owner:** #251 (Phase 6a label redirect route)

| | |
|---|---|
| Route | `GET /<store>/<SKU>` at the site root, not under `/api/v1/`, with an optional trailing slash; the reserved `admin`, `api`, `c`, `media` and `static` names are never store slugs, with or without a trailing slash. When `LABEL_HOST` is set, only that host serves label links (matching ignores case and port); a collected static file is served from the app on every host, every other path on it gets the friendly 404 page, and any other host never answers a label link; when empty there is no host restriction. The short form is `labels.short-link` |
| Store | The path segment is the store slug, matched in any case, with an optional trailing slash: `chirgo` resolves Chirgo Store, and the retired store slugs `kawaii`, `anime`, `llaveros`, `home` and `pamika` stay forever as permanent aliases of `chirgo`'s label links, resolving the same Chirgo Store for labels already printed. Only an active store answers |
| Retired aliases | The five retired slugs are matched ignoring case and resolve only in this label route, never as store slugs: store slug validation rejects them as future store slugs in any case, API `X-Store` never resolves them to a store, and Quetzal never offers or resolves them as a store. They are a separate rejection list, not root blockers, so their label links still reach this route. A retired alias is never part of the redirect target |
| SKU | The last path segment is the variant SKU, matched ignoring case; the variant must belong to the resolved store (Chirgo Store for `chirgo` and every retired alias) |
| Valid variant | The variant, its product and its category must be active, and the variant must belong to the resolved store. Publication and section state do not decide whether the label is valid |
| Publicly visible product | The valid variant's product is published (`catalog.published`) and publicly visible: active product with its category and section active (ADR-0042), with the storefront's usual visibility rules |
| Target template (publicly visible) | `<base>/<store>/p/<product-slug>?variant=<SKU>`, where `<base>` is the absolute storefront base URL, `<store>` is the resolved store's canonical slug (`chirgo`, never a retired alias), `<product-slug>` is the product's slug, and the `variant` query parameter carries the scanned variant's stored SKU, URL-encoded. The section is never part of the URL |
| Target template (fallback) | `https://wa.me/<number>?text=<encoded text>` for a valid variant whose active product is not publicly visible, such as an unpublished product or one in an inactive section |
| Text | `Hola <store name>, me interesa <SKU>`, with the stored SKU and the whole text URL-encoded; for Chirgo Store the store name is `Chirgo Store` |
| Number source | `Store.whatsapp_number` when set; otherwise the shared `LABEL_WHATSAPP_NUMBER` setting, which must be empty or a valid number (a malformed value stops the boot) |
| Absolute base URL | When the store's storefront domain (`Store.domain`) is set, it is a bare lowercase hostname (no scheme, path or port), so `<base>` is always `https://<Store.domain>`. Otherwise it is the single `STOREFRONT_BASE_URL` setting for local development, an absolute origin with scheme, host and optional port, with no trailing slash. The base never comes from the request host |
| Success | `302` to the product page for a publicly visible product, or to the WhatsApp fallback otherwise |
| Unknown or inactive store, SKU, product or category | `404` with the friendly HTML page |
| Missing number for an otherwise valid label | `404` with the friendly HTML page; only the WhatsApp fallback needs a number, so a publicly visible product still redirects without one |
| Other HTTP methods | `405`; `GET` and `HEAD` are accepted |
| Any other root path | Any root path outside the reserved names -> `404` with the friendly HTML page, without a store |

`RESERVED_ROOT_SEGMENTS` in `apps.shared.domain.store` is the one list of names the
platform owns at the root. The label route's negative lookahead is built from it, and store
slug validation rejects those names in any case, so a reserved name can never be a store
slug and every store's label links reach this route. It includes `c`, so no store can
shadow the short route. The retired label-link slugs are rejected as store slugs by their
own rule and never enter this root list, because their paths still belong to the label
route.

### Not-found page

The page is minimal, always carries `X-Robots-Tag: noindex` and a `robots` meta tag with
`noindex`, and leaks no data:

- It shows the phrase "Producto no disponible".
- An unknown or inactive store shows no store name and no contact link.
- A known active store shows its name and a WhatsApp contact link built from the same
  resolved number, with the text `Hola <store name>`. A retired alias resolves to the
  active Chirgo Store, so it shows Chirgo Store's name, never the retired slug.
- It never shows the requested SKU, another store's data, or whether a SKU exists
  somewhere else.

### Placeholders

- `<store>` is the resolved store's canonical slug, which never changes once the store is
  created; today it is `chirgo` for every label link.
- `<SKU>` is the variant SKU, which never changes once created (ADR-0035).
- `<product-slug>` is the product's current slug, as the storefront product page uses it.
- `<base>` is the absolute storefront base URL: `https://<Store.domain>` when the store's
  storefront domain is set (`Store.domain` is a bare lowercase hostname, with no scheme, path
  or port), otherwise `STOREFRONT_BASE_URL`.
- `<number>` is digits only, country code included, as `wa.me` expects them. A store
  number is stored normalized to digits; the shared setting is normalized the same way and
  both follow the same rule (`apps.shared.domain.whatsapp`).
- `<store name>` is the current store name from the database.

## labels.short-link

**Owner:** Phase 4c

The code's field, uniqueness, lifecycle and policy are `catalog.label-code`. The route
`/c/<code>` and the 29-symbol alphabet stay unchanged.

| | |
|---|---|
| Route | `GET /c/<code>` at the site root, not under `/api/v1/`, with an optional trailing slash; the `c` segment is matched in any case (the QR writes the whole link uppercase); `c` is reserved; the same host rules as `labels.label-redirect` |
| Code | Matched ignoring case; the QR writes the whole link in uppercase, using the same 29-symbol alphabet as `catalog.label-code` |
| Store | The code resolves the variant's own store; the path carries no store; the target uses that store's canonical slug (`chirgo`) |
| Valid variant | The same as the normal link: the variant, its product and its category are active. Publication and section state are not required: a piece can be in the shop before its product is published online |
| Publicly visible product | The same as the normal link: the product is published and publicly visible; otherwise the target falls back to WhatsApp |
| Target | The same target rules as the normal link, resolved for the variant's store: `<base>/<store>/p/<product-slug>?variant=<SKU>` for a publicly visible product, or `https://wa.me/<number>?text=<encoded text>` for a valid variant whose active product is not publicly visible |
| Base URL | The same absolute base URL rule as the normal link: `https://<Store.domain>` when set (`Store.domain` is a bare lowercase hostname, with no scheme, path or port), otherwise the single `STOREFRONT_BASE_URL` setting for local development |
| Success | `302` |
| Unknown code, inactive store, variant, product or category | `404` with the same friendly page as the normal link; no data leak |
| Missing number for an otherwise valid label | `404` with the same friendly page; only the WhatsApp fallback needs a number, so a publicly visible product still redirects without one |
| Other methods | `405`; `GET` and `HEAD` accepted |

Phase 5c checkout accepts both forms: a scanned `/c/<code>` path resolves to the
variant; any other path or bare text is a SKU. The target for an unpublished product stays
the WhatsApp fallback rather than a missing product page; see Target rules below.

### Target rules

Both label forms resolve to the same target for the variant's store. A valid variant whose
product is publicly visible redirects to the storefront product page
`<base>/<store>/p/<product-slug>?variant=<SKU>`, with the scanned variant preselected
through the `variant` query parameter carrying its SKU and `<store>` the canonical slug
`chirgo`. A valid variant whose active product is not publicly visible (unpublished, in an
inactive section, and so on) falls back to the store's WhatsApp target, whose text names
the store (`Chirgo Store`) and the SKU, so a label printed while a product is hidden online
never leads to a missing product page. Unknown or inactive store, SKU, product or category
keeps the friendly noindex 404, and a missing WhatsApp number when the fallback is needed
gets the same 404.

The routes, `GET /<store>/<SKU>` and `GET /c/<code>`, both label link forms, the code
alphabet and the permanent retired-slug aliases never change (ADR-0035, ADR-0042).
