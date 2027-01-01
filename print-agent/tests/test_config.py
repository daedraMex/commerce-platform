from pathlib import Path

import pytest

from print_agent.config import (
    AgentConfig,
    ConfigError,
    PrinterConfig,
    StoreConfig,
    default_config_path,
    load_config,
)


def write_config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "print-agent.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_config_reads_stores_and_printers(tmp_path):
    path = write_config(
        tmp_path,
        """
backend_url = "https://api.berlekgroup.com/"
poll_interval_seconds = 5

[[stores]]
slug = "chirgo"
token = "secret-token"

[[printers]]
name = "Aiyin product labels"
role = "product_label"
language = "tspl"
vendor_id = "0x0416"
product_id = "5011"
serial = "B120300001"
usb_port = "4-1.2"
dpi = 203
media = ["keychain_tag_63x22", "label_2x1"]
""",
    )

    config = load_config(path)

    assert config.backend_url == "https://api.berlekgroup.com"
    assert config.poll_interval_seconds == 5
    assert config.stores == (StoreConfig(slug="chirgo", token="secret-token"),)
    assert config.printers == (
        PrinterConfig(
            name="Aiyin product labels",
            role="product_label",
            language="tspl",
            vendor_id="0416",
            product_id="5011",
            serial="B120300001",
            usb_port="4-1.2",
            dpi=203,
            media=("keychain_tag_63x22", "label_2x1"),
        ),
    )


def test_load_config_defaults_poll_interval_to_three_seconds(tmp_path):
    path = write_config(
        tmp_path,
        """
backend_url = "https://api.example.test"
[[stores]]
slug = "chirgo"
token = "secret"
[[printers]]
name = "Aiyin"
role = "product_label"
language = "tspl"
vendor_id = "0416"
product_id = "5011"
serial = "B120300001"
dpi = 203
media = ["keychain_tag_63x22"]
""",
    )

    config = load_config(path)

    assert config.poll_interval_seconds == 3.0
    assert config.printers[0].usb_port is None


def test_load_config_rejects_duplicate_printer_roles(tmp_path):
    path = write_config(
        tmp_path,
        """
backend_url = "https://api.example.test"
[[stores]]
slug = "chirgo"
token = "secret"
[[printers]]
name = "First"
role = "product_label"
language = "tspl"
vendor_id = "0416"
product_id = "5011"
serial = "A"
dpi = 203
media = ["keychain_tag_63x22"]
[[printers]]
name = "Second"
role = "product_label"
language = "tspl"
vendor_id = "0416"
product_id = "5011"
serial = "B"
dpi = 203
media = ["keychain_tag_63x22"]
""",
    )

    with pytest.raises(ConfigError, match="role"):
        load_config(path)


def test_load_config_never_accepts_a_dev_path_as_usb_port(tmp_path):
    path = write_config(
        tmp_path,
        """
backend_url = "https://api.example.test"
[[stores]]
slug = "chirgo"
token = "secret"
[[printers]]
name = "Aiyin"
role = "product_label"
language = "tspl"
vendor_id = "0416"
product_id = "5011"
serial = "B120300001"
usb_port = "/dev/usb/lp0"
dpi = 203
media = ["keychain_tag_63x22"]
""",
    )

    with pytest.raises(ConfigError, match="/dev"):
        load_config(path)


def test_load_config_missing_file_is_a_config_error(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "missing.toml")


def test_default_config_path_lives_outside_the_repository(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))

    assert default_config_path() == tmp_path / ".config/commerce-platform/print-agent.toml"


def test_agent_config_can_be_built_directly_in_tests():
    config = AgentConfig(
        backend_url="https://api.example.test",
        stores=(StoreConfig(slug="chirgo", token="secret"),),
        printers=(),
    )

    assert config.poll_interval_seconds == 3.0
