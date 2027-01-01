from pathlib import Path

from fakes import FakeUsbTransport, usb_device

import print_agent.cli as cli


def write_config(tmp_path: Path, *, usb_port: str = '"4-1.2"') -> Path:
    path = tmp_path / "print-agent.toml"
    path.write_text(
        f"""
backend_url = "https://api.example.test"

[[stores]]
slug = "chirgo"
token = "secret-token"

[[printers]]
name = "Aiyin product labels"
role = "product_label"
language = "tspl"
vendor_id = "0416"
product_id = "5011"
serial = "B120300001"
usb_port = {usb_port}
dpi = 203
media = ["keychain_tag_63x22", "label_2x1"]
""",
        encoding="utf-8",
    )
    return path


def test_calibrate_command_sends_exactly_size_gap_gapdetect_home(monkeypatch, tmp_path):
    config_path = write_config(tmp_path)
    device = usb_device()
    transport = FakeUsbTransport([device])
    monkeypatch.setattr(cli, "PyUsbTransport", lambda: transport)

    exit_code = cli.main(["calibrate", "--role", "product_label", "--config", str(config_path)])

    assert exit_code == 0
    assert transport.writes == [
        (
            device,
            b"SIZE 63 mm,22 mm\r\nGAP 3 mm,0 mm\r\nGAPDETECT\r\nHOME\r\n",
        )
    ]


def test_calibrate_command_accepts_the_media_to_measure(monkeypatch, tmp_path):
    config_path = write_config(tmp_path)
    device = usb_device()
    transport = FakeUsbTransport([device])
    monkeypatch.setattr(cli, "PyUsbTransport", lambda: transport)

    exit_code = cli.main(
        [
            "calibrate",
            "--role",
            "product_label",
            "--media",
            "label_2x1",
            "--config",
            str(config_path),
        ]
    )

    assert exit_code == 0
    assert transport.writes == [
        (
            device,
            b"SIZE 51 mm,25 mm\r\nGAP 3 mm,0 mm\r\nGAPDETECT\r\nHOME\r\n",
        )
    ]


def test_calibrate_command_refuses_an_ambiguous_role(monkeypatch, tmp_path, capsys):
    config_path = write_config(tmp_path, usb_port='""')
    first = usb_device(usb_port="4-1.2")
    second = usb_device(usb_port="4-1.3")
    transport = FakeUsbTransport([first, second])
    monkeypatch.setattr(cli, "PyUsbTransport", lambda: transport)

    exit_code = cli.main(["calibrate", "--role", "product_label", "--config", str(config_path)])

    assert exit_code == 1
    assert transport.writes == []
    assert "ambiguous" in capsys.readouterr().err.lower()


def test_calibrate_command_reports_a_missing_device(monkeypatch, tmp_path, capsys):
    config_path = write_config(tmp_path)
    transport = FakeUsbTransport([])
    monkeypatch.setattr(cli, "PyUsbTransport", lambda: transport)

    exit_code = cli.main(["calibrate", "--role", "product_label", "--config", str(config_path)])

    assert exit_code == 1
    assert transport.writes == []
    assert "not found" in capsys.readouterr().err.lower()


def test_unknown_role_is_a_config_error(tmp_path, capsys):
    config_path = write_config(tmp_path)

    exit_code = cli.main(["calibrate", "--role", "receipt", "--config", str(config_path)])

    assert exit_code == 2
    assert "receipt" in capsys.readouterr().err
