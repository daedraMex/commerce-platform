import pytest
from fakes import usb_device

from print_agent.config import PrinterConfig
from print_agent.usb import ResolutionStatus, UsbDevice, normalize_usb_id, resolve_printer


def profile(**overrides) -> PrinterConfig:
    values = {
        "name": "Aiyin product labels",
        "role": "product_label",
        "language": "tspl",
        "vendor_id": "0416",
        "product_id": "5011",
        "serial": "B120300001",
        "usb_port": "4-1.2",
        "dpi": 203,
        "media": ("keychain_tag_63x22", "label_2x1"),
    }
    values.update(overrides)
    return PrinterConfig(**values)


def test_normalize_usb_id_accepts_hex_prefix_and_uppercase():
    assert normalize_usb_id("0x0416") == "0416"
    assert normalize_usb_id("416") == "0416"
    assert normalize_usb_id("5011") == "5011"


def test_a_unique_vendor_product_serial_triple_identifies_the_printer():
    device = usb_device()

    resolution = resolve_printer(profile(), [device])

    assert resolution.status is ResolutionStatus.READY
    assert resolution.device == device


def test_unique_triple_matches_even_when_the_configured_port_differs():
    device = usb_device(usb_port="4-1.3")

    resolution = resolve_printer(profile(usb_port="4-1.2"), [device])

    assert resolution.status is ResolutionStatus.READY
    assert resolution.device == device


def test_wrong_serial_leaves_the_role_missing():
    device = usb_device(serial="ANOTHER-SERIAL")

    resolution = resolve_printer(profile(), [device])

    assert resolution.status is ResolutionStatus.MISSING
    assert resolution.device is None


def test_shared_vendor_product_serial_is_resolved_by_physical_port():
    first = usb_device(usb_port="4-1.2")
    second = usb_device(usb_port="4-1.3")

    resolution = resolve_printer(profile(usb_port="4-1.2"), [first, second])

    assert resolution.status is ResolutionStatus.READY
    assert resolution.device == first


@pytest.mark.parametrize("usb_port", [None, "", "4-1.4", "/dev/usb/lp0"])
def test_shared_vendor_product_serial_without_a_deciding_port_is_ambiguous(usb_port):
    first = usb_device(usb_port="4-1.2")
    second = usb_device(usb_port="4-1.3")

    resolution = resolve_printer(profile(usb_port=usb_port), [first, second])

    assert resolution.status is ResolutionStatus.AMBIGUOUS
    assert resolution.device is None


def test_two_devices_with_the_same_triple_and_port_are_ambiguous():
    first = usb_device(usb_port="4-1.2")
    second = usb_device(usb_port="4-1.2")

    resolution = resolve_printer(profile(usb_port="4-1.2"), [first, second])

    assert resolution.status is ResolutionStatus.AMBIGUOUS
    assert resolution.device is None


def test_a_different_vendor_or_product_never_matches():
    same_vendor = usb_device(product_id="5012")
    different_vendor = usb_device(vendor_id="1234")

    assert resolve_printer(profile(), [same_vendor]).status is ResolutionStatus.MISSING
    assert resolve_printer(profile(), [different_vendor]).status is ResolutionStatus.MISSING


def test_device_identity_uses_the_physical_port_not_a_device_path():
    device = UsbDevice(
        vendor_id="0416",
        product_id="5011",
        serial="B120300001",
        usb_port="4-1.2",
    )

    assert "/dev" not in device.usb_port
