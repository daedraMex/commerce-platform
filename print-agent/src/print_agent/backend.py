"""Outbound HTTP client for the printing agent API."""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

NEXT_JOB_PATH = "/api/v1/printing/agent/jobs/next/"
RESULT_PATH = "/api/v1/printing/agent/jobs/{job_id}/result/"
HEARTBEAT_PATH = "/api/v1/printing/agent/heartbeat/"


class BackendError(Exception):
    """A request to the backend failed."""


class BackendHttpError(BackendError):
    """The backend answered with an unexpected HTTP status."""

    def __init__(self, status_code: int, body: bytes = b""):
        self.status_code = status_code
        self.body = body
        super().__init__(f"The backend returned HTTP {status_code}.")


class BackendConnectionError(BackendError):
    """The backend could not be reached."""


class InvalidAgentJob(BackendError):
    """A claimed job response could not be decoded."""

    def __init__(self, job_id: int | None, message: str):
        self.job_id = job_id
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class AgentJob:
    """One claimed print job with the exact rendered bytes."""

    id: int
    role: str
    language: str
    media: str
    dpi: int
    copies: int
    attempts: int
    lease_until: str | None
    payload: bytes


class Backend(Protocol):
    """The agent API operations the poller needs."""

    def next_job(self, role: str) -> AgentJob | None: ...

    def report_result(self, job_id: int, status: str, error_code: str = "") -> None: ...

    def heartbeat(self, roles: Sequence[str]) -> object: ...


class HttpBackend:
    """Outbound JSON client for one store's print agent token."""

    def __init__(self, base_url: str, token: str, *, opener=None, timeout: float = 10.0):
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._opener = opener or urlopen
        self._timeout = timeout

    def next_job(self, role: str) -> AgentJob | None:
        status_code, raw = self._request(
            "GET",
            NEXT_JOB_PATH,
            query={"role": role},
        )
        if status_code == 204:
            return None
        if status_code != 200:
            raise BackendHttpError(status_code, raw)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise InvalidAgentJob(None, "The agent job response is not JSON.") from error
        if not isinstance(data, dict):
            raise InvalidAgentJob(None, "The agent job response is not an object.")
        return _parse_agent_job(data)

    def report_result(self, job_id: int, status: str, error_code: str = "") -> None:
        body = {"status": status}
        if error_code:
            body["error_code"] = error_code
        status_code, raw = self._request(
            "POST",
            RESULT_PATH.format(job_id=job_id),
            body=body,
        )
        if status_code != 200:
            raise BackendHttpError(status_code, raw)

    def heartbeat(self, roles: Sequence[str]) -> list[dict]:
        status_code, raw = self._request(
            "POST",
            HEARTBEAT_PATH,
            body={"roles": list(roles)},
        )
        if status_code != 200:
            raise BackendHttpError(status_code, raw)
        if not raw:
            return []
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return []
        return data if isinstance(data, list) else []

    def _request(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, str] | None = None,
        body: dict | None = None,
    ) -> tuple[int, bytes]:
        url = f"{self._base_url}{path}"
        if query:
            url = f"{url}?{urlencode(query)}"
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/json",
        }
        data = None
        if body is not None:
            data = json.dumps(body, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(url, data=data, headers=headers, method=method)
        try:
            response = self._opener(request, timeout=self._timeout)
            with response:
                status_code = getattr(response, "status", None)
                if status_code is None and hasattr(response, "getcode"):
                    status_code = response.getcode()
                raw = response.read()
        except HTTPError as error:
            try:
                error_body = error.read()
            except Exception:
                error_body = b""
            raise BackendHttpError(error.code, error_body) from error
        except (URLError, TimeoutError, OSError) as error:
            raise BackendConnectionError(str(error)) from error
        return int(status_code), raw


def _parse_agent_job(data: dict) -> AgentJob:
    job_id_value = data.get("id")
    job_id = job_id_value if isinstance(job_id_value, int) else None
    try:
        payload = base64.b64decode(data["payload"], validate=True)
        return AgentJob(
            id=int(data["id"]),
            role=str(data["role"]),
            language=str(data["language"]),
            media=str(data["media"]),
            dpi=int(data["dpi"]),
            copies=int(data["copies"]),
            attempts=int(data.get("attempts", 1)),
            lease_until=data.get("lease_until"),
            payload=payload,
        )
    except (KeyError, TypeError, ValueError, binascii.Error) as error:
        raise InvalidAgentJob(job_id, "The agent job response is malformed.") from error
