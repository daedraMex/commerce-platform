"""USB printer identity, resolution and the pyusb transport adapter."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from print_agent.config import PrinterConfig


def normalize_usb_id(value: str | int) -> str:
    """Return a USB vendor/product id as four lowercase hex digits."""
    if isinstance(value, bool):
        raise ValueError("A USB id cannot be a boolean.")
    if isinstance(value, int):
        if value < 0 or value > 0xFFFF:
            raise ValueError("A USB id must fit in sixteen bits.")
        return f"{value:04x}"
    text = str(value).strip().lower()
    if text.startswith("0x"):
        text = text[2:]
    if not text or len(text) > 4 or any(char not in "0123456789abcdef" for char in text):
        raise ValueError(f"{value!r} is not a USB vendor or product id.")
    return text.zfill(4)


@dataclass(frozen=True, slots=True)
class UsbDevice:
    """One connected USB printer identified by its physical properties."""

    vendor_id: str
    product_id: str
    serial: str
    usb_port: str


class ResolutionStatus(StrEnum):
    READY = "ready"
    MISSING = "missing"
    AMBIGUOUS = "ambiguous"


@dataclass(frozen=True, slots=True)
class PrinterResolution:
    status: ResolutionStatus
    device: UsbDevice | None = None


def resolve_printer(
    profile: PrinterConfig,
    devices: Sequence[UsbDevice],
) -> PrinterResolution:
    """Resolve one role's printer, or refuse when the identity is ambiguous."""
    vendor_id = normalize_usb_id(profile.vendor_id)
    product_id = normalize_usb_id(profile.product_id)
    serial = (profile.serial or "").strip()
    matches = [device for device in devices if _same_triple(device, vendor_id, product_id, serial)]
    if not matches:
        return PrinterResolution(ResolutionStatus.MISSING)
    if len(matches) == 1:
        return PrinterResolution(ResolutionStatus.READY, matches[0])

    configured_port = (profile.usb_port or "").strip()
    if not configured_port or configured_port.startswith("/dev/"):
        return PrinterResolution(ResolutionStatus.AMBIGUOUS)
    by_port = [device for device in matches if (device.usb_port or "").strip() == configured_port]
    if len(by_port) == 1:
        return PrinterResolution(ResolutionStatus.READY, by_port[0])
    return PrinterResolution(ResolutionStatus.AMBIGUOUS)


def _same_triple(
    device: UsbDevice,
    vendor_id: str,
    product_id: str,
    serial: str,
) -> bool:
    try:
        device_vendor = normalize_usb_id(device.vendor_id)
        device_product = normalize_usb_id(device.product_id)
    except ValueError:
        return False
    return (
        device_vendor == vendor_id
        and device_product == product_id
        and (device.serial or "").strip() == serial
    )


class PrinterTransport(Protocol):
    """The USB operations the agent needs; implemented by pyusb or a fake."""

    def list_devices(self) -> Sequence[UsbDevice]: ...

    def write(self, device: UsbDevice, data: bytes) -> None: ...


class UsbError(Exception):
    """A USB enumeration or write failed."""


class UsbEnumerationError(UsbError):
    """The connected USB printers could not be listed."""


class UsbWriteError(UsbError):
    """The bytes could not be written to the printer."""


class PyUsbTransport:
    """pyusb-backed transport for Linux USB thermal printers."""

    def __init__(self) -> None:
        self._handles: dict[UsbDevice, object] = {}

    def list_devices(self) -> list[UsbDevice]:
        try:
            import usb.core
        except ImportError as error:
            raise UsbEnumerationError("pyusb is not installed.") from error
        try:
            found = usb.core.find(find_all=True)
        except Exception as error:
            raise UsbEnumerationError(str(error)) from error

        devices: list[UsbDevice] = []
        handles: dict[UsbDevice, object] = {}
        for handle in found or ():
            try:
                serial = handle.serial_number or ""
            except Exception:
                serial = ""
            try:
                identity = UsbDevice(
                    vendor_id=normalize_usb_id(int(handle.idVendor)),
                    product_id=normalize_usb_id(int(handle.idProduct)),
                    serial=str(serial),
                    usb_port=_physical_port_path(handle),
                )
            except (TypeError, ValueError):
                continue
            devices.append(identity)
            handles[identity] = handle
        self._handles = handles
        return devices

    def write(self, device: UsbDevice, data: bytes) -> None:
        handle = self._handles.get(device)
        if handle is None:
            raise UsbWriteError("The USB device is not connected.")
        try:
            import usb.core
            import usb.util

            try:
                if handle.is_kernel_driver_active(0):
                    handle.detach_kernel_driver(0)
            except (AttributeError, NotImplementedError, usb.core.USBError):
                pass
            handle.set_configuration()
            configuration = handle.get_active_configuration()
            interface = configuration[(0, 0)]
            endpoint = usb.util.find_descriptor(
                interface,
                custom_match=lambda candidate: (
                    usb.util.endpoint_direction(candidate.bEndpointAddress) == usb.util.ENDPOINT_OUT
                ),
            )
            if endpoint is None:
                raise UsbWriteError("The printer has no USB OUT endpoint.")
            endpoint.write(data)
        except UsbWriteError:
            raise
        except Exception as error:
            raise UsbWriteError(str(error)) from error


def _physical_port_path(handle) -> str:
    bus = getattr(handle, "bus", None)
    port_numbers = getattr(handle, "port_numbers", None)
    if bus is not None and port_numbers:
        return f"{bus}-{'.'.join(str(number) for number in port_numbers)}"
    port_number = getattr(handle, "port_number", None)
    if bus is not None and port_number is not None:
        return f"{bus}-{port_number}"
    return ""
