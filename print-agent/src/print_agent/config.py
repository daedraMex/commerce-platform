"""Load the agent's per-store token and per-printer configuration from TOML."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from print_agent.usb import normalize_usb_id

KNOWN_ROLES = frozenset({"product_label", "receipt", "shipping_label"})
KNOWN_LANGUAGES = frozenset({"tspl", "escpos"})


class ConfigError(ValueError):
    """The agent configuration is missing or invalid."""


@dataclass(frozen=True, slots=True)
class StoreConfig:
    slug: str
    token: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class PrinterConfig:
    name: str
    role: str
    language: str
    vendor_id: str
    product_id: str
    serial: str
    dpi: int
    media: tuple[str, ...]
    usb_port: str | None = None


@dataclass(frozen=True, slots=True)
class AgentConfig:
    backend_url: str
    stores: tuple[StoreConfig, ...]
    printers: tuple[PrinterConfig, ...]
    poll_interval_seconds: float = 3.0


def default_config_path() -> Path:
    return Path.home() / ".config" / "commerce-platform" / "print-agent.toml"


def load_config(path: Path) -> AgentConfig:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ConfigError(f"Cannot read config file {path}: {error}") from error
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"Invalid TOML in {path}: {error}") from error

    backend_url = _required_str(data, "backend_url", "config").rstrip("/")
    if not backend_url.startswith(("http://", "https://")):
        raise ConfigError("backend_url must start with http:// or https://.")
    poll_interval = _poll_interval(data)
    stores = _stores(data)
    printers = _printers(data)
    return AgentConfig(
        backend_url=backend_url,
        stores=stores,
        printers=printers,
        poll_interval_seconds=poll_interval,
    )


def _poll_interval(data: dict) -> float:
    raw = data.get("poll_interval_seconds", 3)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or raw <= 0:
        raise ConfigError("poll_interval_seconds must be a positive number.")
    return float(raw)


def _stores(data: dict) -> tuple[StoreConfig, ...]:
    raw_stores = data.get("stores")
    if not isinstance(raw_stores, list) or not raw_stores:
        raise ConfigError("The config needs at least one [[stores]] entry.")
    stores: list[StoreConfig] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_stores):
        if not isinstance(raw, dict):
            raise ConfigError(f"stores[{index}] must be a table.")
        slug = _required_str(raw, "slug", f"stores[{index}]").strip()
        token = _required_str(raw, "token", f"stores[{index}]")
        if slug in seen:
            raise ConfigError(f"Duplicate store slug {slug!r}.")
        seen.add(slug)
        stores.append(StoreConfig(slug=slug, token=token))
    return tuple(stores)


def _printers(data: dict) -> tuple[PrinterConfig, ...]:
    raw_printers = data.get("printers", [])
    if not isinstance(raw_printers, list):
        raise ConfigError("printers must be an array of tables.")
    printers: list[PrinterConfig] = []
    seen_roles: set[str] = set()
    for index, raw in enumerate(raw_printers):
        if not isinstance(raw, dict):
            raise ConfigError(f"printers[{index}] must be a table.")
        printers.append(_printer(raw, index))
        role = printers[-1].role
        if role in seen_roles:
            raise ConfigError(
                f"Duplicate printer role {role!r}; a role maps to one physical printer."
            )
        seen_roles.add(role)
    return tuple(printers)


def _printer(raw: dict, index: int) -> PrinterConfig:
    where = f"printers[{index}]"
    name = _required_str(raw, "name", where).strip()
    role = _required_str(raw, "role", where).strip().lower()
    if role not in KNOWN_ROLES:
        raise ConfigError(f"{where}.role {role!r} is not a known printer role.")
    language = _required_str(raw, "language", where).strip().lower()
    if language not in KNOWN_LANGUAGES:
        raise ConfigError(f"{where}.language {language!r} is not a known print language.")
    vendor_id = _usb_id(raw, "vendor_id", where)
    product_id = _usb_id(raw, "product_id", where)
    serial = _required_str(raw, "serial", where).strip()
    dpi = raw.get("dpi")
    if isinstance(dpi, bool) or not isinstance(dpi, int) or dpi <= 0:
        raise ConfigError(f"{where}.dpi must be a positive integer.")
    media = _media(raw, where)
    usb_port = _usb_port(raw, where)
    return PrinterConfig(
        name=name,
        role=role,
        language=language,
        vendor_id=vendor_id,
        product_id=product_id,
        serial=serial,
        usb_port=usb_port,
        dpi=dpi,
        media=media,
    )


def _usb_id(raw: dict, key: str, where: str) -> str:
    if key not in raw:
        raise ConfigError(f"{where}.{key} is required.")
    try:
        return normalize_usb_id(raw[key])
    except ValueError as error:
        raise ConfigError(f"{where}.{key} is invalid: {error}") from error


def _media(raw: dict, where: str) -> tuple[str, ...]:
    value = raw.get("media")
    if not isinstance(value, list) or not value:
        raise ConfigError(f"{where}.media must be a non-empty array.")
    media = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ConfigError(f"{where}.media entries must be non-empty strings.")
        media.append(item.strip())
    return tuple(media)


def _usb_port(raw: dict, where: str) -> str | None:
    value = raw.get("usb_port")
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigError(f"{where}.usb_port must be a string.")
    value = value.strip()
    if not value:
        return None
    if value.startswith("/dev/"):
        raise ConfigError(
            f"{where}.usb_port must be the physical USB port path, never a /dev path."
        )
    return value


def _required_str(raw: dict, key: str, where: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}.{key} is required and must be a non-empty string.")
    return value
