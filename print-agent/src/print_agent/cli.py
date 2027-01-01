"""Command line entry point for the print agent."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from print_agent.agent import PrintAgent
from print_agent.backend import HttpBackend
from print_agent.calibration import UnsupportedMediaError, calibrate_printer
from print_agent.config import AgentConfig, ConfigError, default_config_path, load_config
from print_agent.usb import (
    PrinterTransport,
    PyUsbTransport,
    ResolutionStatus,
    UsbError,
    resolve_printer,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="print-agent",
        description="Outbound Linux print agent for USB thermal printers.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to the print agent TOML config (outside the repository).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Poll the backend and print jobs.")
    run_parser.add_argument("--config", type=Path, default=argparse.SUPPRESS)

    calibrate_parser = subparsers.add_parser(
        "calibrate",
        help="Send SIZE, GAP, GAPDETECT and HOME to one role's printer.",
    )
    calibrate_parser.add_argument("--config", type=Path, default=argparse.SUPPRESS)
    calibrate_parser.add_argument("--role", required=True, help="Printer role to calibrate.")
    calibrate_parser.add_argument(
        "--media",
        default=None,
        help="Media to measure; defaults to the role's first configured media.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config_path = args.config if getattr(args, "config", None) else default_config_path()
    try:
        config = load_config(config_path)
    except ConfigError as error:
        print(f"print-agent: {error}", file=sys.stderr)
        return 2

    if args.command == "calibrate":
        return _calibrate(config, args.role, args.media)
    return _run(config)


def _run(config: AgentConfig) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    transport = PyUsbTransport()
    backends = {store.slug: HttpBackend(config.backend_url, store.token) for store in config.stores}
    agent = PrintAgent(config=config, backends=backends, transport=transport)
    try:
        agent.run_forever()
    except KeyboardInterrupt:
        return 0
    return 0


def _calibrate(config: AgentConfig, role: str, media: str | None) -> int:
    profile = next((item for item in config.printers if item.role == role), None)
    if profile is None:
        print(f"print-agent: no printer is configured for role {role!r}.", file=sys.stderr)
        return 2
    transport: PrinterTransport = PyUsbTransport()
    try:
        devices = list(transport.list_devices())
    except UsbError as error:
        print(f"print-agent: USB enumeration failed: {error}", file=sys.stderr)
        return 1
    resolution = resolve_printer(profile, devices)
    if resolution.status is ResolutionStatus.MISSING or resolution.device is None:
        if resolution.status is ResolutionStatus.AMBIGUOUS:
            print(
                f"print-agent: the printer for role {role!r} is ambiguous; "
                "check the serial and physical usb_port.",
                file=sys.stderr,
            )
        else:
            print(
                f"print-agent: the printer for role {role!r} was not found.",
                file=sys.stderr,
            )
        return 1
    if not profile.media:
        print(f"print-agent: role {role!r} has no configured media.", file=sys.stderr)
        return 2
    chosen_media = media or profile.media[0]
    try:
        calibrate_printer(transport, resolution.device, chosen_media)
    except (UnsupportedMediaError, UsbError) as error:
        print(f"print-agent: calibration failed: {error}", file=sys.stderr)
        return 1
    print(f"Calibrated role {role!r} for media {chosen_media!r}.")
    return 0
