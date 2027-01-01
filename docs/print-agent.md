# Print agent

The print agent is the small service on the shop computer that prints product labels
(Phase 4c), sales receipts (Phase 5c) and shipping labels (Phase 6b) without a browser
dialog. It connects out to the backend, never the other way around, so the shop is never
exposed to the internet. ADR-0040 and `docs/contracts/printing.md` record the decision and
the wire contract; this file is the runbook.

## Where it runs

- The shop computer runs Pop!_OS or Ubuntu LTS. Windows is not supported in this phase.
- Python 3.12 and `uv` are installed; the service runs from the `print-agent/` directory
  of this repository as a systemd unit, once.
- The printers are attached by USB. The agent identifies each one by vendor id, product id
  and serial number while that combination is unique among the connected printers. If two
  connected printers share all three, it uses the physical USB port path, such as `4-1.2`,
  never a `/dev/usb/lpN` path. If it cannot decide without ambiguity, the role is offline
  and nothing is printed on another device. Each printer stays in the same physical USB
  port; connect it to that port every time.
- The agent is language-agnostic: it writes the bytes the backend rendered. Product labels
  are TSPL now; receipts are ESC/POS in Phase 5c.

## Configuration

The config file lives outside the repository, for example
`~/.config/commerce-platform/print-agent.toml`, is readable only by the service user
(`chmod 600`), and is never committed. It holds one token per store and one profile per
physical printer.

```toml
backend_url = "https://api.berlekgroup.com"
poll_interval_seconds = 3

[[stores]]
slug = "chirgo"
token = "<token from the backend command>"

[[printers]]
name = "Aiyin product labels"
role = "product_label"
language = "tspl"
vendor_id = "0416"
product_id = "5011"
serial = "B120300001"
usb_port = "4-1.2"
dpi = 203
media = ["keychain_tag_63x22", "label_2x1"]

[[printers]]
name = "Zendio shipping labels"
role = "shipping_label"
language = "tspl"
vendor_id = "<vendor id from lsusb>"
product_id = "<product id from lsusb>"
serial = "<the Zendio's USB serial>"
usb_port = "<the port path, such as 4-1.3>"
dpi = 203
media = ["shipping_4x6"]
```

The triple (vendor id, product id, serial) is matched first. When two connected printers
report the same triple — the Aiyin's `B120300001` looks like a factory default that
another printer with the same `YICHIP3121` chip can repeat — the agent uses `usb_port` as
the tie-breaker. The physical port path is not a `/dev` path and does not change unless the
cable moves; each printer stays in its same physical USB port. A role is never printed on
another role's device. If the role's device is missing or its identity is ambiguous, the
agent does not claim that role's jobs; they stay in the backend and the role is shown
offline.

## Tokens

- Create one token per store with
  `create_print_agent_token --store chirgo [--name <label>]`. It prints the plaintext
  token once; copy it into the config and never commit it.
- Revoke it with `revoke_print_agent_token --store chirgo` (or `--id`/`--token`). The
  agent's next request gets `401`; its jobs stay pending until a new token is installed.
- The token grants only the agent endpoints of its store. It is not a staff session.

## USB permissions (udev)

The service user needs write access to the printers. Add a udev rule for the vendor and
product ids (use the real values from `lsusb`, never placeholders), then reload:

```bash
sudo tee /etc/udev/rules.d/99-commerce-printers.rules >/dev/null <<'EOF'
SUBSYSTEM=="usb", ATTR{idVendor}=="<vendor id>", ATTR{idProduct}=="<product id>", MODE="0660", GROUP="printers"
EOF
sudo udevadm control --reload-rules
sudo udevadm trigger
```

Add the service user to the `printers` group. The identity in the config — the serial, or
the physical port when two devices share it — not the rule, selects which role a device
serves.

## Calibration

After changing a label roll or reconnecting a printer, its gap must be measured with
`GAPDETECT` before the next print. A printer that has not measured the gap can start the
bitmap at the wrong y or feed the label wrong, and the three-dot keychain QR is the first
thing to fail. After a roll change, run calibration by hand for that role:

```bash
cd print-agent
uv run print-agent calibrate --role product_label --config ~/.config/commerce-platform/print-agent.toml
# after loading the 2x1" roll instead:
uv run print-agent calibrate --role product_label --media label_2x1 --config ~/.config/commerce-platform/print-agent.toml
```

The command writes exactly these commands, in this order, to that role's printer and no
other device:

```text
SIZE <width> mm,<height> mm
GAP 3 mm,0 mm
GAPDETECT
HOME
```

`SIZE` uses the renderer's media dimensions (`63 mm,22 mm` for `keychain_tag_63x22`,
`51 mm,25 mm` for `label_2x1`); without `--media` the role's first configured media is
used. The agent also runs this same sequence once automatically when a role's device
reappears after being missing (for example after a USB reconnect). It never calibrates
before a normal job: `GAPDETECT` feeds label stock and wastes a label, so a normal job
writes only the bytes the backend rendered. After calibrating, print a test label and scan
it.

## systemd

Install `print-agent.service` with the entry point below. It starts on boot, restarts on
failure, runs as the service user, and opens no port.

```ini
[Unit]
Description=commerce-platform print agent
After=network-online.target

[Service]
Type=simple
User=shop
WorkingDirectory=/opt/commerce-platform/print-agent
ExecStart=/opt/commerce-platform/print-agent/.venv/bin/print-agent --config /home/shop/.config/commerce-platform/print-agent.toml run
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

## Running and testing

- Run locally: `cd print-agent && uv run print-agent --config ~/.config/commerce-platform/print-agent.toml run`. It polls every few seconds (three by default), claims one job per present role with the 60-second lease, and treats `204` as no work.
- Local tests: `cd print-agent && uv run pytest`. They use a fake USB transport, a fake
  device identity and a fake backend; they cover claim, the 60-second lease, report,
  heartbeat, missing device, wrong serial, a shared vendor/product/serial resolved by the
  physical port, an ambiguous role that stays offline, no fallback, and calibration on
  reconnect. They never open a real USB device in CI.
- Before printing in bulk, print one test label from Quetzal on the Aiyin and scan it with
  the USB scanner and a phone camera. The keychain tag carries the short link; the 2x1
  label carries the normal link.
- The GitHub Actions job that runs these tests is a human change under `.github/`; the
  agent ticket only provides the test command above.

## Troubleshooting

| Symptom | Check |
|---|---|
| `401` from the backend | The store token is missing, revoked, or copied with whitespace. |
| A role is offline in Quetzal | The USB device is unplugged, the identity in the config does not match, or the service user cannot open the device (udev). |
| Two printers report the same vendor/product/serial | Set each profile's `usb_port` to its physical port and keep each printer in that port; if the agent still cannot tell them apart, the role stays offline. |
| A job stays pending | The role's device is absent or ambiguous; the agent never prints a role on another printer. |
| A label prints on the wrong printer | Stop the agent and fix the role identity (serial, or port when the serial repeats); the backend never chooses a device. |
| Labels start at the wrong y or the keychain QR is cut | The printer was not calibrated after a roll change or reconnect; run `print-agent calibrate --role product_label` (`SIZE`, `GAP`, `GAPDETECT`, `HOME`) before printing. |
| Nothing prints | Check the service logs, the backend heartbeat and the printer's media. |

## Security

- The shop computer never accepts an inbound connection.
- Each store has its own token, hashed in the backend and shown once.
- The config holds the plaintext tokens and stays outside the repository, readable only by
  the service user.
- A role never falls back to another printer.
