# Orders contracts

The contracts of the orders module, as merged code implements them (ADR-0031). Each
heading is a contract id for a ticket's **Contracts** section. A pull request that changes
one updates this file and every consumer in the same pull request.

## orders.order-item-section-snapshot

**Owner:** #397

Every **OrderItem** keeps the **Section** it was sold under at the time the item is created,
because a category may move to another section and a section may be deactivated later
(ADR-0042). The snapshot has three parts:

| Field | Meaning |
|---|---|
| `section` | Reference (foreign key) to the `Section` the item was sold under |
| `section_name` | Copy of the section's `name` at the time of sale |
| `section_slug` | Copy of the section's `slug` at the time of sale |

The snapshot is taken when the item is created, from the variant's product's category's
section:

- `section` is that section's reference; `section_name` and `section_slug` are copied from
  it in the same transaction. A later rename of the section does not change the copies.
- A **bundle**'s component items are order items in their own right: each component keeps
  its own product's section, not the section of the bundle or of another component.
- Moving a category to another section changes the section of products created or sold
  after the move, never an existing order item's snapshot.
- Deactivating a section never changes or clears an existing order item's snapshot. The
  section is deactivated, never deleted, so the reference stays valid.
- Reporting reads the snapshot's section reference, not the product's current category:
  moving a category to another section never rewrites a past period. Rows display the
  referenced section's current `name` and `slug`, as stated in the report contract.
- Production starts empty, so there is no backfill migration for existing order items.

## orders.section-sales-report

**Owner:** #397

The **section sales report** (GLOSSARY.md) shows what a store sold per section, per sales
channel, or by both, over a day, week, month or year (ADR-0042).

### Endpoint and permission

- Route: `GET /api/v1/staff/orders/section-sales-report/`.
- Store-scoped: it requires the `X-Store` header and every query filters by the request's
  store.
- Staff endpoint. Authorization happens inside the use case through the `Authorizer` with
  the permission `orders.view_sales`, held by `owner` and `store_admin`; a staff member
  without that permission gets `403` with code `permission_denied`, even if the route is
  reachable. The permission is seeded and granted to `owner` and `store_admin` only by a
  reversible data migration.
- Errors use RFC 9457 problem details with a stable `code`:
  - a missing or unknown store keeps the standard `400` store problem details;
  - an invalid `period`, `date` or `dimension` returns `400` with code `validation_error`;
  - a staff member without `orders.view_sales` gets `403` with code `permission_denied`.

### Parameters

| Parameter | Values | Default | Meaning |
|---|---|---|---|
| `period` | `day`, `week`, `month`, `year` | `day` | Size of the reporting period |
| `date` | `YYYY-MM-DD` | today in the **store timezone** | Any date inside the period to resolve |
| `dimension` | `section`, `channel`, `section_channel` | `section` | Breakdown dimension |

- The period is resolved in the store's **Store timezone**, never UTC. The store keeps that
  timezone in a validated IANA timezone field (`Store.timezone`, default
  `America/Mexico_City`, invalid names rejected); the application settings stay in UTC.
- A `day` is that calendar day; a `week` is Monday to Sunday; a `month` is its calendar
  month; a `year` is its calendar year.
- `date` may be any date within the requested period, not only its first day; the response
  always states the resolved period.

### Response

```json
{
  "period": {
    "start": "2026-12-28",
    "end": "2026-12-28",
    "timezone": "America/Mexico_City"
  },
  "dimension": "section_channel",
  "totals": {
    "amount": "1234.50",
    "pieces": 12
  },
  "rows": [
    {
      "section": {"id": 1, "name": "Kawaii", "slug": "kawaii"},
      "channel": "in_person",
      "amount": "1234.50",
      "pieces": 12
    }
  ]
}
```

- `period.start` and `period.end` are the resolved first and last dates of the period,
  inclusive, in the store's timezone; both are present for every period.
- `totals` sums every row: `amount` and `pieces`.
- Each row carries only the requested dimension fields plus `amount` and `pieces`:
  - `dimension=section`: `section`, where `id` is the snapshot's section reference and
    `name` and `slug` are that section's current values;
  - `dimension=channel`: `channel`;
  - `dimension=section_channel`: both `section` and `channel`.
- Rows group by the snapshot's section reference (`section` id), never by the copied name
  or slug. A section that is renamed during the period appears as one row with its
  current `name` and `slug`; sections are never deleted, so the reference always resolves.
- `amount` is in MXN with IVA included (ADR-0023), serialized as a decimal string;
  `pieces` is an integer. A section that had no activity is absent from `rows`.

### Counting rules

- Only **paid** orders count, in the period of their **payment date**, resolved in the
  store's timezone. Layaways and quotes never count, nor do canceled or unpaid orders.
- A line's amount is what was actually charged for that line after discounts, gross of
  refunds and returns. All sales channels count; the report does not exclude any channel.
- Refunds and returns are subtracted only in the period in which they happen, attributed
  to the original order item's section snapshot and channel, never to the section or
  channel of anything current. A line paid in March and fully returned in April counts in
  March and is subtracted only in April.
- A return subtracts its pieces and its amount in the period of the return. A refund
  without a returned piece count reduces the amount only, in the period of the refund.
  Discounts are applied before assigning line amounts.
- Grouping keys on the snapshot's section reference (`section` id), never on the copied
  name or slug. The row shows the section's current `name` and `slug` (sections are never
  deleted), so a section renamed mid-period appears as one row. A deactivated section
  still appears under its reference, and moving a category to another section never
  rewrites a past period.
- Bundle component items count under their own section snapshot.
