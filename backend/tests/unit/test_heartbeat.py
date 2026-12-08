import logging

from apps.shared.heartbeat import HEARTBEAT_TIMEOUT_SECONDS, ping_heartbeat

HEARTBEAT_URL = "https://uptime.betterstack.com/api/v1/heartbeat/secret-token"


class FakeResponse:
    def read(self):
        return b"ok"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, error=None):
        self.error = error
        self.request = None
        self.timeout = None

    def __call__(self, request, timeout):
        self.request = request
        self.timeout = timeout
        if self.error is not None:
            raise self.error
        return FakeResponse()


def test_an_empty_heartbeat_url_does_nothing():
    opener = FakeOpener()

    assert ping_heartbeat("", opener=opener) is False
    assert opener.request is None


def test_a_heartbeat_pings_the_configured_url():
    opener = FakeOpener()

    assert ping_heartbeat(HEARTBEAT_URL, opener=opener) is True
    assert opener.request.full_url == HEARTBEAT_URL
    assert opener.request.method == "GET"
    assert opener.timeout == HEARTBEAT_TIMEOUT_SECONDS


def test_a_failed_heartbeat_is_logged_without_a_token_and_does_not_raise(caplog):
    caplog.set_level(logging.WARNING, logger="apps.shared.heartbeat")

    assert ping_heartbeat(HEARTBEAT_URL, opener=FakeOpener(OSError("unreachable"))) is False
    assert "secret-token" not in caplog.text
    assert "Heartbeat ping failed" in caplog.text


def test_a_schemeless_heartbeat_url_never_raises_and_never_logs_the_token(caplog):
    caplog.set_level(logging.WARNING, logger="apps.shared.heartbeat")

    def opener(request, timeout):
        raise AssertionError("the URL must be rejected before a request is opened")

    result = ping_heartbeat(
        "uptime.example/api/v1/heartbeat/secret-token",
        opener=opener,
    )

    assert result is False
    assert "secret-token" not in caplog.text
    assert "Heartbeat ping failed" in caplog.text
