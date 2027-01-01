"""Gap calibration for a thermal printer role, using the renderer's media sizes."""

from __future__ import annotations

from print_agent.usb import PrinterTransport, UsbDevice

MEDIA_DIMENSIONS_MM: dict[str, tuple[int, int]] = {
    "keychain_tag_63x22": (63, 22),
    "label_2x1": (51, 25),
}

GAP_COMMAND = "GAP 3 mm,0 mm"


class UnsupportedMediaError(ValueError):
    """Calibration has no known size for this media."""


def calibration_stream(media: str) -> bytes:
    """Return exactly SIZE, GAP, GAPDETECT and HOME, each ending in CRLF."""
    try:
        width_mm, height_mm = MEDIA_DIMENSIONS_MM[media]
    except KeyError as error:
        raise UnsupportedMediaError(f"Unknown media for calibration: {media!r}.") from error
    commands = [
        f"SIZE {width_mm} mm,{height_mm} mm",
        GAP_COMMAND,
        "GAPDETECT",
        "HOME",
    ]
    return "".join(f"{command}\r\n" for command in commands).encode("ascii")


def calibrate_printer(
    transport: PrinterTransport,
    device: UsbDevice,
    media: str,
) -> None:
    """Write the calibration sequence to this role's printer, never another."""
    transport.write(device, calibration_stream(media))
