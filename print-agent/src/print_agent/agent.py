"""The outbound poller that claims, prints, calibrates and reports."""

from __future__ import annotations

import logging
import time

from print_agent.backend import AgentJob, Backend, BackendError, InvalidAgentJob
from print_agent.calibration import UnsupportedMediaError, calibrate_printer
from print_agent.config import AgentConfig, PrinterConfig
from print_agent.usb import (
    PrinterTransport,
    ResolutionStatus,
    UsbDevice,
    UsbError,
    resolve_printer,
)

ROLE_UNKNOWN = "unknown"
ROLE_ONLINE = "online"
ROLE_OFFLINE = "offline"


class PrintAgent:
    """Poll each store's roles, print only on the resolved printer, and report."""

    def __init__(
        self,
        *,
        config: AgentConfig,
        backends: dict[str, Backend],
        transport: PrinterTransport,
        logger: logging.Logger | None = None,
    ):
        self._config = config
        self._backends = backends
        self._transport = transport
        self._log = logger or logging.getLogger(__name__)
        self._role_state: dict[str, str] = {}
        self._role_device: dict[str, UsbDevice] = {}

    def run_cycle(self) -> None:
        devices = self._list_devices()
        active = self._resolve_active_roles(devices)
        online_roles = list(active)
        self._send_heartbeats(online_roles)
        for store in self._config.stores:
            backend = self._backends.get(store.slug)
            if backend is None:
                self._log.error("No backend configured for store %s.", store.slug)
                continue
            for profile, device in active.values():
                self._poll_role(backend, profile, device)

    def run_forever(self) -> None:
        while True:
            try:
                self.run_cycle()
            except Exception:
                self._log.exception("Print agent cycle failed.")
            time.sleep(self._config.poll_interval_seconds)

    def _list_devices(self) -> list[UsbDevice]:
        try:
            return list(self._transport.list_devices())
        except UsbError as error:
            self._log.error("USB enumeration failed: %s", error)
            return []

    def _resolve_active_roles(
        self,
        devices: list[UsbDevice],
    ) -> dict[str, tuple[PrinterConfig, UsbDevice]]:
        active: dict[str, tuple[PrinterConfig, UsbDevice]] = {}
        for profile in self._config.printers:
            resolution = resolve_printer(profile, devices)
            previous = self._role_state.get(profile.role, ROLE_UNKNOWN)
            if resolution.status is not ResolutionStatus.READY or resolution.device is None:
                if resolution.status is ResolutionStatus.AMBIGUOUS:
                    self._log.warning("Printer role %s is ambiguous.", profile.role)
                self._role_state[profile.role] = ROLE_OFFLINE
                self._role_device.pop(profile.role, None)
                continue

            device = resolution.device
            if previous == ROLE_OFFLINE:
                if not self._auto_calibrate(profile, device):
                    self._role_state[profile.role] = ROLE_OFFLINE
                    self._role_device.pop(profile.role, None)
                    continue
            self._role_state[profile.role] = ROLE_ONLINE
            self._role_device[profile.role] = device
            active[profile.role] = (profile, device)
        return active

    def _auto_calibrate(self, profile: PrinterConfig, device: UsbDevice) -> bool:
        if not profile.media:
            self._log.error("Printer role %s has no configured media.", profile.role)
            return False
        try:
            calibrate_printer(self._transport, device, profile.media[0])
        except (UnsupportedMediaError, UsbError) as error:
            self._log.error("Calibration failed for role %s: %s", profile.role, error)
            return False
        self._log.info("Calibrated printer role %s after reconnect.", profile.role)
        return True

    def _send_heartbeats(self, online_roles: list[str]) -> None:
        for store in self._config.stores:
            backend = self._backends.get(store.slug)
            if backend is None:
                continue
            try:
                backend.heartbeat(online_roles)
            except BackendError as error:
                self._log.error("Heartbeat failed for store %s: %s", store.slug, error)

    def _poll_role(self, backend: Backend, profile: PrinterConfig, device: UsbDevice) -> None:
        try:
            job = backend.next_job(profile.role)
        except InvalidAgentJob as error:
            self._log.error("Invalid job response for role %s: %s", profile.role, error)
            if error.job_id is not None:
                self._report(backend, error.job_id, "failed", "invalid_payload")
            return
        except BackendError as error:
            self._log.error("Could not claim a job for role %s: %s", profile.role, error)
            return
        if job is None:
            return
        self._process_job(backend, profile, device, job)

    def _process_job(
        self,
        backend: Backend,
        profile: PrinterConfig,
        device: UsbDevice,
        job: AgentJob,
    ) -> None:
        if job.role != profile.role:
            self._report(backend, job.id, "failed", "role_mismatch")
            return
        if job.language != profile.language:
            self._report(backend, job.id, "failed", "language_mismatch")
            return
        if job.dpi != profile.dpi:
            self._report(backend, job.id, "failed", "dpi_mismatch")
            return
        if job.media not in profile.media:
            self._report(backend, job.id, "failed", "media_unsupported")
            return
        try:
            self._transport.write(device, job.payload)
        except UsbError as error:
            self._log.error("Writing job %s failed: %s", job.id, error)
            self._report(backend, job.id, "failed", "write_failed")
            return
        self._report(backend, job.id, "printed")

    def _report(
        self,
        backend: Backend,
        job_id: int,
        status: str,
        error_code: str = "",
    ) -> None:
        try:
            backend.report_result(job_id, status, error_code=error_code)
        except BackendError as error:
            self._log.error("Reporting job %s failed: %s", job_id, error)
