---
status: accepted
---

# Product labels are rendered as bitmaps and printed by an outbound local agent

A browser cannot send a TSPL stream to a USB thermal printer, and the shop is not reachable from the internet, so printing cannot be a browser dialog or an inbound connection to the shop. The printer's own QRCODE command also builds the long label links wrongly on the Aiyin (Beeprt) printer, and firmware fonts are unreliable for Spanish accents. The backend therefore renders the whole label, text and QR, as a one-bit bitmap in the printer's language, stores it as a print job, and a small agent on the shop computer pulls jobs over an outbound HTTPS connection and writes them to the printer over USB.

The agent is Linux-only for now. It identifies each printer by USB vendor id, product id and serial number when that combination is unique among the printers connected at that moment; if two connected printers share all three, it tells them apart by physical USB port, the port path such as `4-1.2`, never by a `/dev` path. The Aiyin reports as a generic `POS-58 Printer` from `YICHIP3121` (vendor `0416`, product `5011`, serial `B120300001`), and that serial looks like a factory default that another printer with the same chip can repeat, so the serial alone is not proof. If the agent cannot tell which device a role means without ambiguity, that role is offline and prints nothing; it never falls back to another printer. The shop connects each printer to the same physical port every time. Every job names a printer role, such as product label, receipt or shipping label; the agent maps roles to devices and never falls back to another printer when the role's device is missing, so a product label is never printed on the shipping printer. The agent polls every few seconds (short polling, not a long poll, because production runs a small number of synchronous gunicorn workers), claims one job with a 60-second lease, writes it, and reports the result. Delivery is at-least-once; an occasional duplicate label is discarded.

The two label formats have their own QR specification: the 63x22 mm keychain tag uses the short link in uppercase, error correction M, three dots per module (25 modules, 9.4 mm, a 75x75-dot symbol) with a white margin, centered vertically in its 11 mm face, from y=88 to y=176 at y=94, never at the edge because the printer can shift about 0.7 mm; the 2x1" label uses the normal link exactly as stored, error correction M, five dots per module (33 modules, 20.6 mm), centered in its half. Both are rendered at 203 dpi and decoded in tests. The tested TSPL header includes SPEED 2; without it the paper advances too fast, the three-dot QR comes out squashed and does not scan.

## Considered Options

- The browser print dialog or WebUSB: rejected. It cannot print TSPL from a phone, it needs a dialog, and WebUSB does not work on the phone.
- The printer's cloud service: rejected. It adds an external provider and its own credentials for a job a local agent does.
- A long poll or a WebSocket: rejected. A held request occupies a synchronous gunicorn worker, and one agent serving five stores would block the API.
- The printer's QRCODE and TEXT commands: rejected. The QR is wrong for long links and the fonts are not reliable for Spanish.
- Whole-label bitmaps plus an outbound local agent: chosen.

## Consequences

- A new `printing` module owns print jobs, per-store agent tokens, the renderer and the agent API; a new `print-agent/` service runs at the shop.
- Labels are rendered when the job is created, so a later catalog edit does not change a queued label.
- A printer is identified by vendor, product and serial only while that triple is unique among the connected printers; a repeated serial is resolved by the physical USB port, and an ambiguous role stays offline instead of printing on the wrong device.
- After a roll change or reconnect, the printer is gap-calibrated with `GAPDETECT` before the next print; without the calibration the label can start at the wrong y.
- A store's agent token is a secret, hashed in the database and shown once when created; the shop computer never accepts an inbound connection.
- Phase 5c's receipt and Phase 6b's shipping label use the same agent with their own printer roles; only product labels are implemented in Phase 4c.
- The agent test command exists for a GitHub Actions job, but the workflow file is changed by a human pull request because `.github/` is a protected path.
