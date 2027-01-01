"""Shared fakes for print-agent tests: USB transport, device identity and backend."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from print_agent.backend import AgentJob, BackendHttpError
from print_agent.usb import UsbDevice, UsbWriteError

LEASE_SECONDS = 60


def utcnow() -> datetime:
    return datetime.now(UTC)


def usb_device(
    *,
    vendor_id: str = "0416",
    product_id: str = "5011",
    serial: str = "B120300001",
    usb_port: str = "4-1.2",
) -> UsbDevice:
    return UsbDevice(
        vendor_id=vendor_id,
        product_id=product_id,
        serial=serial,
        usb_port=usb_port,
    )


class FakeUsbTransport:
    """In-memory USB transport that records every write and never opens a device."""

    def __init__(self, devices=()):
        self.connected = list(devices)
        self.writes: list[tuple[UsbDevice, bytes]] = []
        self.write_errors: dict[UsbDevice, Exception] = {}

    def list_devices(self) -> list[UsbDevice]:
        return list(self.connected)

    def write(self, device: UsbDevice, data: bytes) -> None:
        if device not in self.connected:
            raise UsbWriteError("The USB device is not connected.")
        error = self.write_errors.get(device)
        if error is not None:
            raise error
        self.writes.append((device, data))

    def plug(self, device: UsbDevice) -> None:
        self.connected.append(device)

    def unplug(self, device: UsbDevice) -> None:
        self.connected.remove(device)

    def writes_to(self, device: UsbDevice) -> list[bytes]:
        return [data for written_device, data in self.writes if written_device == device]

    def written_bytes(self) -> bytes:
        return b"".join(data for _device, data in self.writes)


@dataclass
class FakeJob:
    id: int
    role: str
    payload: bytes
    language: str = "tspl"
    media: str = "keychain_tag_63x22"
    dpi: int = 203
    copies: int = 1
    attempts: int = 0
    status: str = "pending"
    error_code: str = ""
    lease_until: datetime | None = None
    claimed_by: object | None = None


class FakeBackend:
    """In-memory implementation of the agent API, including 60-second leases."""

    def __init__(self, *, clock=utcnow):
        self._clock = clock
        self._next_id = 1
        self.jobs: dict[int, FakeJob] = {}
        self.calls: list[tuple] = []
        self.heartbeats: list[list[str]] = []
        self.role_last_seen: dict[str, datetime] = {}

    @property
    def now(self) -> datetime:
        return self._clock()

    def add_job(
        self,
        *,
        role: str = "product_label",
        payload: bytes = b"SIZE 63 mm,22 mm\r\nPRINT 1\r\n",
        language: str = "tspl",
        media: str = "keychain_tag_63x22",
        dpi: int = 203,
        copies: int = 1,
        job_id: int | None = None,
    ) -> FakeJob:
        job_id = job_id if job_id is not None else self._next_id
        self._next_id = max(self._next_id, job_id + 1)
        job = FakeJob(
            id=job_id,
            role=role,
            payload=payload,
            language=language,
            media=media,
            dpi=dpi,
            copies=copies,
        )
        self.jobs[job.id] = job
        return job

    def claim_externally(self, job_id: int, *, lease_until: datetime | None = None) -> None:
        job = self.jobs[job_id]
        job.status = "claimed"
        job.attempts += 1
        job.claimed_by = object()
        job.lease_until = lease_until or self.now + timedelta(seconds=LEASE_SECONDS)

    def next_job(self, role: str) -> AgentJob | None:
        now = self.now
        for job in self.jobs.values():
            if job.status == "claimed" and job.lease_until is not None and job.lease_until <= now:
                job.status = "pending"
                job.lease_until = None
                job.claimed_by = None
        self.calls.append(("next_job", role))
        for job in sorted(self.jobs.values(), key=lambda item: item.id):
            if job.role != role or job.status != "pending":
                continue
            job.status = "claimed"
            job.attempts += 1
            job.claimed_by = self
            job.lease_until = now + timedelta(seconds=LEASE_SECONDS)
            return AgentJob(
                id=job.id,
                role=job.role,
                language=job.language,
                media=job.media,
                dpi=job.dpi,
                copies=job.copies,
                attempts=job.attempts,
                lease_until=job.lease_until.isoformat(),
                payload=job.payload,
            )
        return None

    def report_result(self, job_id: int, status: str, error_code: str = "") -> None:
        self.calls.append(("report_result", job_id, status, error_code))
        job = self.jobs.get(job_id)
        if job is None:
            raise BackendHttpError(404, b"")
        if job.claimed_by is not self:
            if job.status == status:
                return
            raise BackendHttpError(404, b"")
        if job.status in ("printed", "failed"):
            if job.status == status:
                return
            raise BackendHttpError(409, b"")
        if job.status != "claimed":
            raise BackendHttpError(404, b"")
        if status == "failed" and not error_code:
            raise BackendHttpError(422, b"")
        job.status = status
        job.error_code = error_code if status == "failed" else ""
        job.lease_until = None

    def heartbeat(self, roles) -> list[dict]:
        roles = list(roles)
        self.calls.append(("heartbeat", tuple(roles)))
        self.heartbeats.append(roles)
        now = self.now
        for role in roles:
            self.role_last_seen[role] = now
        return [{"role": role, "last_seen_at": now.isoformat(), "online": True} for role in roles]

    def next_roles(self) -> list[str]:
        return [call[1] for call in self.calls if call[0] == "next_job"]


@dataclass
class FakeHttpResponse:
    status: int
    body: bytes = b""

    def read(self) -> bytes:
        return self.body

    def getcode(self) -> int:
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


class FakeHttpOpener:
    """Fake urllib opener that returns queued responses and records requests."""

    def __init__(self, responses=()):
        self.responses = deque(responses)
        self.requests = []

    def add(self, status: int, body: bytes = b"") -> None:
        self.responses.append(FakeHttpResponse(status, body))

    def add_error(self, error: Exception) -> None:
        self.responses.append(error)

    def __call__(self, request, timeout=None):
        self.requests.append((request, timeout))
        item = self.responses.popleft()
        if isinstance(item, Exception):
            raise item
        return item


def request_headers(request) -> dict[str, str]:
    return {key.lower(): value for key, value in request.header_items()}
