# Printing contracts

The contracts of the printing feature, as merged code implements them (ADR-0031). Each
heading is a contract id for a ticket's **Contracts** section. A pull request that changes
one updates this file and every consumer in the same pull request.

## printing.print-job

**Owner:** Phase 4c

A **print job** (GLOSSARY.md) is one request to print one label or receipt. It belongs to
one store and is stored with the bytes already rendered, so a later catalog edit does not
change a queued job.

| Field | Meaning |
|---|---|
| `store` | The store the job belongs to; every query filters by it |
| `variant` | The `ProductVariant` the label was rendered for, when there is one |
| `role` | The **printer role** (GLOSSARY.md): `product_label` in Phase 4c; `receipt` and `shipping_label` are added by their phases |
| `language` | `tspl` for product labels; `escpos` for receipts when Phase 5c adds them |
| `media` | `keychain_tag_63x22` or `label_2x1` in Phase 4c |
| `dpi` | `203` in Phase 4c; a job is rendered for this dpi |
| `copies` | Positive integer; the TSPL stream ends with `PRINT <copies>` |
| `payload` | The rendered printer stream (TSPL now), stored as bytes; blanked after retention |
| `payload_pruned_at` | When the retention task blanked the payload, if it did |
| `status` | `pending`, `claimed`, `printed` or `failed` |
| `lease_until` | Set while `claimed`; a claimed job whose lease expires returns to `pending` |
| `attempts` | How many times an agent claimed it |
| `error_code` | Stable code for a failed job, such as `printer_unavailable` or `write_failed` |
| `requested_by` | The staff user who created it, when there is one |
| `claimed_by` | The agent token that currently holds the lease, or held it when it finished |
| `created_at`, `updated_at` | UTC |

- A job is created and rendered in one transaction; the renderer runs before the save.
- `pending` → `claimed` → `printed | failed`; `claimed` → `pending` only when the lease
  expires. A `printed` or `failed` job never changes state; a reprint creates a new job.
- The agent claim is atomic per store and role; it never claims a job for another store.
- Delivery is at-least-once. The agent reports a result by job id; reporting the same
  result twice is a no-op. A crash after printing and before reporting can print the label
  again.

## printing.staff-api

**Owner:** Phase 4c

| | |
|---|---|
| Create | `POST /api/v1/printing/jobs/` |
| Read | `GET /api/v1/printing/jobs/<id>/` |
| Scope | Store-scoped, `X-Store` required; the job's store is `request.store` |
| Authorization | `catalog.manage` through the `Authorizer` port inside the use case; a user without it gets 403 |
| Body | `variant` (id), `copies` (positive integer). The server chooses `role`, `language`, `media`, `dpi` and the label content |
| Format rule | A piece variant of a `keychain_tag` category uses `product_label`, `tspl`, `keychain_tag_63x22` and the short link; every pack variant and every `standard_2x1` piece uses `product_label`, `tspl`, `label_2x1` and the normal link |
| Label code | For a keychain-tag piece, the catalog service generates or returns the variant's label code before rendering |
| Response | `201` with the job id, variant, status, role, language, media, dpi, copies, attempts and error code; reading returns the same view |
| Unknown or another store's variant | `404`; never another store's data |
| Other methods | `405` |

The label job is created from the product page (Phase 4c) and from batch labels (Phase
5c). The staff API is in the OpenAPI schema and the generated client.

## printing.agent-auth

**Owner:** Phase 4c

- A **print agent token** belongs to one store. `create_print_agent_token --store <slug>
  [--name <label>]` prints the plaintext token once on stdout and stores only its SHA-256
  hex digest. `revoke_print_agent_token` accepts `--id`, `--token` or `--store`; revoking
  by store revokes every active token of that store.
- The agent sends it as a bearer token on every agent request. Missing or invalid: `401`.
- The token identifies the store; agent endpoints are global (no `X-Store`). A job claimed
  with one store's token is never visible to another store's token.
- The token is not a staff session and grants only the agent endpoints.
- The agent endpoints are not in the public OpenAPI schema.

## printing.agent-api

**Owner:** Phase 4c

| | |
|---|---|
| Next job | `GET /api/v1/printing/agent/jobs/next/?role=<role>`; `204` when there is no `pending` job for the token's store and role. A `200` carries the job id, role, language, media, dpi, copies, attempts, lease and the TSPL stream base64-encoded in `payload` |
| Claim | The `next` call atomically claims the oldest pending job and sets `claimed` with a 60-second lease; the claim is per store and role. An expired lease returns to `pending` before the claim |
| Result | `POST /api/v1/printing/agent/jobs/<id>/result/` with `status=printed|failed` and, on failure, `error_code`; only the token's store and the claiming agent may report. Reporting the same result twice is `200` and changes nothing |
| Heartbeat | `POST /api/v1/printing/agent/heartbeat/` with `{"roles": [...]}` for the devices present; it updates only those roles' last-seen time and returns each role's last heartbeat and online state |
| Polling | The agent polls every ~3 seconds; production runs three synchronous gunicorn workers, so a long poll or a WebSocket is not used |
| Offline | A role with no heartbeat for 30 seconds is offline; its jobs stay `pending` and are never printed on another role |
| Errors | A claim whose store or role does not match, or a result for a job not claimed by this agent, is `404`; a malformed body is `422` |

The agent API is not in the public OpenAPI schema.

## printing.label-render

**Owner:** Phase 4c

The renderer produces a TSPL stream at 203 dpi. Every face is a one-bit bitmap; bit 0 is
black. The bitmap width is a multiple of 8 dots. The stream is byte-exact: every command
line ends in `\r\n`, and the bitmap bytes follow the `BITMAP` command's last comma with no
newline between them, so the printer never reads a bitmap byte as a command:

```text
SIZE <width> mm,<height> mm\r\n
GAP 3 mm,0 mm\r\n
DIRECTION 1\r\n
REFERENCE 0,0\r\n
SPEED 2\r\n
DENSITY 12\r\n
CLS\r\n
BITMAP <x>,<y>,<width_bytes>,<height>,0,<bitmap bytes>\r\n
PRINT <copies>\r\n
```

`SPEED 2` is required: without it the paper advances too fast, the three-dot keychain
QR comes out squashed and does not scan. The exact stream that printed and scanned on
the Aiyin for the keychain tag is
`SIZE 63 mm,22 mm\r\nGAP 3 mm,0 mm\r\nDIRECTION 1\r\nREFERENCE 0,0\r\nSPEED 2\r\nDENSITY 12\r\nCLS\r\nBITMAP 0,0,63,176,0,<bytes>\r\nPRINT <copies>\r\n`.

**Media**

| Media | Size | Bitmap | Layout |
|---|---|---|---|
| `keychain_tag_63x22` | 63x22 mm | 504x176 dots | The left 30 mm is the non-printable tail. The printable 33x22 mm area is folded horizontally into two faces of about 31x11 mm. The bottom face is the front; the top face is the back, rotated 180 degrees. The 75x75-dot QR is placed at x=266, y=94 (the 88..176 front face, vertically centered), never at the edge, because the printer can shift about 0.7 mm. The store name sits to the right of the QR in bold at 18 dots, shrinking to no less than 14 dots or wrapping to two lines to fit, keeping 16 dots to the outer edge. The back face uses a 14-dot product name (up to two lines), 12-dot option values and the full SKU at 14 dots, never truncated; because the die-cut face starts about 2 mm after the 30 mm tail, its text starts 16 dots from the outer edge and stops 24 dots before the tail side, a usable width of 224 dots. |
| `label_2x1` | 51x25 mm (2x1") | 408x200 dots | One face. The QR is centered in its half; the text is in the other half, with the store name in bold, keeping 16 dots to the right edge. |

**Content**

| Media | Text | QR |
|---|---|---|
| `keychain_tag_63x22` | Front: the store name to the right of the QR in bold, 16 dots from the outer edge. Back: the product name at 14 dots (up to two lines, with the variant's option values at 12 dots if they fit, truncated if not) and the full SKU at 14 dots, never truncated, between 16 dots from the outer edge and 24 dots from the tail side. | The short link `HTTPS://Q.BERLEKGROUP.COM/C/<CODE>` written in uppercase, error correction M, 3 dots per module, a 75x75-dot symbol (25 modules, 9.4 mm), with a white quiet margin, at x=266 on the 88..176 front face, vertically centered at y=94. |
| `label_2x1` | The store name in bold, the product name, the variant's option values and the full SKU. | The normal link exactly as generated, not uppercased, error correction M, 5 dots per module, 33 modules (20.6 mm), with a white quiet margin. |

- Neither format prints a price (ADR-0038).
- The label's variant text is the category's option value labels in schema order, joined
  with `" · "`; the SKU is never truncated.
- The keychain QR is on the bottom face; the back face is rotated 180 degrees so both
  faces read upright once the tag is folded.
- The `2x1` label is used for every pack variant, whatever its category's
  `label_format`; the keychain tag is only for a piece of a `keychain_tag` category.
- Tests decode the QR of each format and assert the exact link and code; they also assert
  the media dimensions, the width in bytes, the header (including `SPEED 2`), the keychain
  QR's vertical centering, that no price appears, and, with long text, that no black pixel
  lands in the keychain tail/outer margins or the 2x1 right margin.

## printing.printer-roles

**Owner:** Phase 4c

| Role | Language | Media | Phase |
|---|---|---|---|
| `product_label` | `tspl` | `keychain_tag_63x22`, `label_2x1` | 4c |
| `receipt` | `escpos` | `receipt_58` | 5c |
| `shipping_label` | `tspl` | `shipping_4x6` | 6b |

- The agent config maps a role to one physical printer by USB vendor id, product id and
  serial number when that combination is unique among the connected printers; if two
  connected printers share all three, it uses the physical USB port path (for example
  `4-1.2`) as the tie-breaker, never a `/dev` path. If it cannot decide without ambiguity,
  the role is offline and its jobs stay pending; it never falls back. Each printer stays in
  the same USB port.
- A job never falls back to another device. If the role's device is missing, the agent
  does not claim that role's jobs; the jobs stay `pending` and the role is shown offline.
- A device with a different dpi or language than the job is refused; the job fails with a
  visible code, never prints on another printer.
- The backend never knows a device's serial; the agent reports only role status.

## printing.retention

**Owner:** Phase 4c

A print job keeps its status for 30 days. The Celery task
`apps.printing.tasks.prune_print_job_payloads` (daily, and callable for one store)
blanks the rendered payload of `printed` and `failed` jobs older than 30 days, records
`payload_pruned_at` and keeps the status row, so recent troubleshooting still works
without keeping label images forever. A `pending` or `claimed` job older than 30 days
keeps its payload: it must never be claimed with an empty payload and reported printed
with nothing printed.
