import base64
import json
from urllib.error import HTTPError, URLError

import pytest
from fakes import FakeHttpOpener, request_headers

from print_agent.backend import (
    BackendConnectionError,
    BackendHttpError,
    HttpBackend,
    InvalidAgentJob,
)


def next_job_body(**overrides) -> bytes:
    body = {
        "id": 17,
        "role": "product_label",
        "language": "tspl",
        "media": "keychain_tag_63x22",
        "dpi": 203,
        "copies": 1,
        "attempts": 1,
        "lease_until": "2027-01-01T00:01:00+00:00",
        "payload": base64.b64encode(b"rendered bytes\x00\xff").decode("ascii"),
    }
    body.update(overrides)
    return json.dumps(body).encode("utf-8")


def test_next_job_sends_bearer_token_and_decodes_the_rendered_payload():
    opener = FakeHttpOpener()
    opener.add(200, next_job_body())
    backend = HttpBackend("https://api.example.test/", "secret-token", opener=opener)

    job = backend.next_job("product_label")

    assert job is not None
    assert job.id == 17
    assert job.role == "product_label"
    assert job.language == "tspl"
    assert job.media == "keychain_tag_63x22"
    assert job.dpi == 203
    assert job.copies == 1
    assert job.attempts == 1
    assert job.payload == b"rendered bytes\x00\xff"
    request, timeout = opener.requests[0]
    assert request.full_url == (
        "https://api.example.test/api/v1/printing/agent/jobs/next/?role=product_label"
    )
    assert request.get_method() == "GET"
    assert request_headers(request)["authorization"] == "Bearer secret-token"
    assert timeout and timeout > 0


def test_next_job_204_means_no_work():
    opener = FakeHttpOpener()
    opener.add(204)
    backend = HttpBackend("https://api.example.test", "secret-token", opener=opener)

    assert backend.next_job("product_label") is None


def test_report_result_posts_printed_and_failed_bodies():
    opener = FakeHttpOpener()
    opener.add(200, b"{}")
    opener.add(200, b"{}")
    backend = HttpBackend("https://api.example.test", "secret-token", opener=opener)

    backend.report_result(17, "printed")
    backend.report_result(18, "failed", error_code="write_failed")

    printed_request = opener.requests[0][0]
    assert printed_request.full_url == (
        "https://api.example.test/api/v1/printing/agent/jobs/17/result/"
    )
    assert printed_request.get_method() == "POST"
    assert json.loads(printed_request.data) == {"status": "printed"}
    assert request_headers(printed_request)["content-type"] == "application/json"
    assert request_headers(printed_request)["authorization"] == "Bearer secret-token"

    failed_request = opener.requests[1][0]
    assert failed_request.full_url == (
        "https://api.example.test/api/v1/printing/agent/jobs/18/result/"
    )
    assert json.loads(failed_request.data) == {
        "status": "failed",
        "error_code": "write_failed",
    }


def test_heartbeat_posts_only_the_roles_present():
    opener = FakeHttpOpener()
    opener.add(200, b"[]")
    backend = HttpBackend("https://api.example.test", "secret-token", opener=opener)

    backend.heartbeat(["product_label"])

    request = opener.requests[0][0]
    assert request.full_url == "https://api.example.test/api/v1/printing/agent/heartbeat/"
    assert request.get_method() == "POST"
    assert json.loads(request.data) == {"roles": ["product_label"]}


def test_an_http_error_keeps_its_status_code():
    opener = FakeHttpOpener()
    opener.add_error(
        HTTPError(
            "https://api.example.test/api/v1/printing/agent/heartbeat/",
            401,
            "Unauthorized",
            hdrs=None,
            fp=None,
        )
    )
    backend = HttpBackend("https://api.example.test", "secret-token", opener=opener)

    with pytest.raises(BackendHttpError) as raised:
        backend.heartbeat(["product_label"])

    assert raised.value.status_code == 401


def test_a_connection_error_is_a_backend_error():
    opener = FakeHttpOpener()
    opener.add_error(URLError("connection refused"))
    backend = HttpBackend("https://api.example.test", "secret-token", opener=opener)

    with pytest.raises(BackendConnectionError):
        backend.next_job("product_label")


def test_invalid_base64_payload_names_the_job_id():
    opener = FakeHttpOpener()
    opener.add(200, next_job_body(payload="not base64!"))
    backend = HttpBackend("https://api.example.test", "secret-token", opener=opener)

    with pytest.raises(InvalidAgentJob) as raised:
        backend.next_job("product_label")

    assert raised.value.job_id == 17
