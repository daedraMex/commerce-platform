from datetime import timedelta

from fakes import FakeBackend, FakeUsbTransport, usb_device

from print_agent.agent import PrintAgent
from print_agent.calibration import calibration_stream
from print_agent.config import AgentConfig, PrinterConfig, StoreConfig
from print_agent.usb import UsbWriteError

CALIBRATION_KEYCHAIN = b"SIZE 63 mm,22 mm\r\nGAP 3 mm,0 mm\r\nGAPDETECT\r\nHOME\r\n"


def store() -> StoreConfig:
    return StoreConfig(slug="chirgo", token="secret-token")


def printer(**overrides) -> PrinterConfig:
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


def make_agent(transport, backend, *printers) -> PrintAgent:
    config = AgentConfig(
        backend_url="https://api.example.test",
        stores=(store(),),
        printers=printers or (printer(),),
    )
    return PrintAgent(
        config=config,
        backends={"chirgo": backend},
        transport=transport,
    )


def test_poll_claims_one_job_writes_exact_bytes_and_reports_printed():
    device = usb_device()
    transport = FakeUsbTransport([device])
    backend = FakeBackend()
    payload = b"SIZE 63 mm,22 mm\r\nBITMAP 0,0,1,1,0,\x00\xff\r\nPRINT 1\r\n"
    job = backend.add_job(payload=payload, media="keychain_tag_63x22")
    agent = make_agent(transport, backend)

    agent.run_cycle()

    assert transport.writes == [(device, payload)]
    assert backend.heartbeats == [["product_label"]]
    assert job.status == "printed"
    assert job.error_code == ""
    assert job.attempts == 1
    assert ("report_result", job.id, "printed", "") in backend.calls


def test_poll_treats_no_work_as_204_and_keeps_polling():
    device = usb_device()
    transport = FakeUsbTransport([device])
    backend = FakeBackend()
    agent = make_agent(transport, backend)

    agent.run_cycle()

    assert backend.next_roles() == ["product_label"]
    assert transport.writes == []
    assert backend.heartbeats == [["product_label"]]
    assert backend.calls == [
        ("heartbeat", ("product_label",)),
        ("next_job", "product_label"),
    ]


def test_claimed_job_is_not_reclaimed_before_the_60_second_lease_expires():
    now = [FakeBackend().now]

    def clock():
        return now[0]

    device = usb_device()
    transport = FakeUsbTransport([device])
    backend = FakeBackend(clock=clock)
    payload = b"label bytes"
    job = backend.add_job(payload=payload)
    backend.claim_externally(job.id, lease_until=now[0] + timedelta(seconds=60))
    agent = make_agent(transport, backend)

    agent.run_cycle()
    assert job.status == "claimed"
    assert transport.writes == []

    now[0] = now[0] + timedelta(seconds=61)
    agent.run_cycle()

    assert job.status == "printed"
    assert job.attempts == 2
    assert transport.writes == [(device, payload)]


def test_missing_device_leaves_the_role_offline_and_the_job_pending():
    transport = FakeUsbTransport([])
    backend = FakeBackend()
    job = backend.add_job()
    agent = make_agent(transport, backend)

    agent.run_cycle()

    assert backend.heartbeats == [[]]
    assert backend.next_roles() == []
    assert job.status == "pending"
    assert job.attempts == 0
    assert transport.writes == []


def test_wrong_serial_is_missing_and_never_prints():
    transport = FakeUsbTransport([usb_device(serial="DIFFERENT")])
    backend = FakeBackend()
    job = backend.add_job()
    agent = make_agent(transport, backend)

    agent.run_cycle()

    assert backend.heartbeats == [[]]
    assert job.status == "pending"
    assert transport.writes == []


def test_shared_vendor_product_serial_is_resolved_by_the_physical_port():
    first = usb_device(usb_port="4-1.2")
    second = usb_device(usb_port="4-1.3")
    transport = FakeUsbTransport([first, second])
    backend = FakeBackend()
    payload = b"for the printer in port 4-1.2"
    job = backend.add_job(payload=payload)
    agent = make_agent(transport, backend, printer(usb_port="4-1.2"))

    agent.run_cycle()

    assert transport.writes_to(first) == [payload]
    assert transport.writes_to(second) == []
    assert job.status == "printed"


def test_shared_vendor_product_serial_resolves_the_other_port_too():
    first = usb_device(usb_port="4-1.2")
    second = usb_device(usb_port="4-1.3")
    transport = FakeUsbTransport([first, second])
    backend = FakeBackend()
    payload = b"for the printer in port 4-1.3"
    job = backend.add_job(payload=payload)
    agent = make_agent(transport, backend, printer(usb_port="4-1.3"))

    agent.run_cycle()

    assert transport.writes_to(first) == []
    assert transport.writes_to(second) == [payload]
    assert job.status == "printed"


def test_an_ambiguous_role_stays_offline_and_prints_nothing():
    first = usb_device(usb_port="4-1.2")
    second = usb_device(usb_port="4-1.3")
    transport = FakeUsbTransport([first, second])
    backend = FakeBackend()
    job = backend.add_job()
    agent = make_agent(transport, backend, printer(usb_port=None))

    agent.run_cycle()

    assert backend.heartbeats == [[]]
    assert backend.next_roles() == []
    assert job.status == "pending"
    assert transport.writes == []


def test_a_role_never_falls_back_to_another_role_printer():
    product_device = usb_device(serial="PRODUCT-SERIAL", usb_port="4-1.2")
    shipping_device = usb_device(serial="SHIPPING-SERIAL", usb_port="4-1.3")
    transport = FakeUsbTransport([shipping_device])
    backend = FakeBackend()
    product_job = backend.add_job(
        payload=b"product label",
        role="product_label",
        media="keychain_tag_63x22",
    )
    shipping_job = backend.add_job(
        payload=b"shipping label",
        role="shipping_label",
        media="shipping_4x6",
    )
    agent = make_agent(
        transport,
        backend,
        printer(
            role="product_label",
            serial="PRODUCT-SERIAL",
            usb_port="4-1.2",
            media=("keychain_tag_63x22", "label_2x1"),
        ),
        printer(
            role="shipping_label",
            serial="SHIPPING-SERIAL",
            usb_port="4-1.3",
            media=("shipping_4x6",),
        ),
    )

    agent.run_cycle()

    assert backend.heartbeats == [["shipping_label"]]
    assert backend.next_roles() == ["shipping_label"]
    assert product_job.status == "pending"
    assert shipping_job.status == "printed"
    assert transport.writes_to(shipping_device) == [b"shipping label"]
    assert transport.writes_to(product_device) == []


def test_language_mismatch_fails_the_job_without_writing():
    device = usb_device()
    transport = FakeUsbTransport([device])
    backend = FakeBackend()
    job = backend.add_job(language="escpos")
    agent = make_agent(transport, backend)

    agent.run_cycle()

    assert transport.writes == []
    assert job.status == "failed"
    assert job.error_code == "language_mismatch"
    assert ("report_result", job.id, "failed", "language_mismatch") in backend.calls


def test_dpi_mismatch_fails_the_job_without_writing():
    device = usb_device()
    transport = FakeUsbTransport([device])
    backend = FakeBackend()
    job = backend.add_job(dpi=300)
    agent = make_agent(transport, backend)

    agent.run_cycle()

    assert transport.writes == []
    assert job.status == "failed"
    assert job.error_code == "dpi_mismatch"


def test_unsupported_media_fails_the_job_without_writing():
    device = usb_device()
    transport = FakeUsbTransport([device])
    backend = FakeBackend()
    job = backend.add_job(media="label_2x1")
    agent = make_agent(
        transport,
        backend,
        printer(media=("keychain_tag_63x22",)),
    )

    agent.run_cycle()

    assert transport.writes == []
    assert job.status == "failed"
    assert job.error_code == "media_unsupported"


def test_write_failure_reports_failed_with_an_error_code():
    device = usb_device()
    transport = FakeUsbTransport([device])
    transport.write_errors[device] = UsbWriteError("pipe stalled")
    backend = FakeBackend()
    job = backend.add_job()
    agent = make_agent(transport, backend)

    agent.run_cycle()

    assert job.status == "failed"
    assert job.error_code == "write_failed"
    assert ("report_result", job.id, "failed", "write_failed") in backend.calls


def test_a_normal_job_writes_no_gapdetect_or_home():
    device = usb_device()
    transport = FakeUsbTransport([device])
    backend = FakeBackend()
    payload = b"SIZE 63 mm,22 mm\r\nGAP 3 mm,0 mm\r\nCLS\r\nPRINT 1\r\n"
    backend.add_job(payload=payload)
    agent = make_agent(transport, backend)

    agent.run_cycle()

    assert transport.writes == [(device, payload)]
    assert b"GAPDETECT" not in transport.written_bytes()
    assert b"HOME" not in transport.written_bytes()


def test_a_reconnect_triggers_exactly_one_calibration():
    device = usb_device()
    transport = FakeUsbTransport([device])
    backend = FakeBackend()
    agent = make_agent(transport, backend)

    agent.run_cycle()
    assert transport.writes == []

    transport.unplug(device)
    agent.run_cycle()
    assert backend.heartbeats[-1] == []
    assert transport.writes == []

    payload = b"job after reconnect"
    job = backend.add_job(payload=payload)
    transport.plug(device)
    agent.run_cycle()

    assert transport.writes == [(device, CALIBRATION_KEYCHAIN), (device, payload)]
    assert calibration_stream("keychain_tag_63x22") == CALIBRATION_KEYCHAIN
    assert job.status == "printed"

    agent.run_cycle()
    assert transport.writes == [(device, CALIBRATION_KEYCHAIN), (device, payload)]


def test_first_appearance_after_starting_missing_calibrates_once():
    device = usb_device()
    transport = FakeUsbTransport([])
    backend = FakeBackend()
    agent = make_agent(transport, backend)

    agent.run_cycle()
    assert backend.heartbeats == [[]]

    transport.plug(device)
    agent.run_cycle()
    assert transport.writes == [(device, CALIBRATION_KEYCHAIN)]

    agent.run_cycle()
    assert transport.writes == [(device, CALIBRATION_KEYCHAIN)]
