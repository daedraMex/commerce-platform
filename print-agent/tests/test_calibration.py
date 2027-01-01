import pytest
from fakes import FakeUsbTransport, usb_device

from print_agent.calibration import (
    UnsupportedMediaError,
    calibrate_printer,
    calibration_stream,
)


def test_keychain_calibration_stream_is_exactly_size_gap_gapdetect_home():
    assert calibration_stream("keychain_tag_63x22") == (
        b"SIZE 63 mm,22 mm\r\nGAP 3 mm,0 mm\r\nGAPDETECT\r\nHOME\r\n"
    )


def test_label_2x1_calibration_stream_uses_the_renderer_dimensions():
    assert calibration_stream("label_2x1") == (
        b"SIZE 51 mm,25 mm\r\nGAP 3 mm,0 mm\r\nGAPDETECT\r\nHOME\r\n"
    )


def test_calibrate_printer_writes_the_stream_to_that_physical_device():
    device = usb_device()
    transport = FakeUsbTransport([device])

    calibrate_printer(transport, device, "keychain_tag_63x22")

    assert transport.writes == [
        (
            device,
            b"SIZE 63 mm,22 mm\r\nGAP 3 mm,0 mm\r\nGAPDETECT\r\nHOME\r\n",
        )
    ]


def test_unknown_media_is_refused_before_writing_anything():
    device = usb_device()
    transport = FakeUsbTransport([device])

    with pytest.raises(UnsupportedMediaError):
        calibrate_printer(transport, device, "unknown_media")

    assert transport.writes == []
