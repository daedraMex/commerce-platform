import importlib

import environ
import sentry_sdk
from django.test import override_settings
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration

from config import observability


def test_sentry_is_not_initialised_without_a_dsn(monkeypatch):
    calls = []
    monkeypatch.setattr(observability.sentry_sdk, "init", lambda **kwargs: calls.append(kwargs))

    assert observability.init_sentry(dsn="", release="1.0.0", environment="") is False
    assert calls == []


def test_sentry_initialises_with_pii_off_and_the_release(monkeypatch):
    calls = []
    monkeypatch.setattr(observability.sentry_sdk, "init", lambda **kwargs: calls.append(kwargs))

    assert (
        observability.init_sentry(
            dsn="https://public@example.com/1",
            release="1.2.3",
            environment="production",
        )
        is True
    )

    options = calls[0]
    assert options["dsn"] == "https://public@example.com/1"
    assert options["release"] == "1.2.3"
    assert options["environment"] == "production"
    assert {type(integration) for integration in options["integrations"]} == {
        DjangoIntegration,
        CeleryIntegration,
    }


def test_the_real_sdk_accepts_the_options_and_collects_no_personal_data():
    # The other tests fake sentry_sdk.init, so they cannot catch an option the
    # installed SDK rejects. This one builds a real client (it sends nothing).
    try:
        assert observability.init_sentry(
            dsn="https://public@example.com/1", release="1.2.3", environment="staging"
        )
        collection = sentry_sdk.get_client().options["data_collection"]
    finally:
        sentry_sdk.init(dsn=None)

    assert collection["user_info"] is False
    assert collection["cookies"]["mode"] == "off"
    assert collection["http_bodies"] == []
    assert collection["url_query_params"]["mode"] == "off"
    assert collection["stack_frame_variables"] is False
    assert collection["database_query_data"] is False
    assert collection["queues"] is False


def test_an_empty_environment_is_not_sent(monkeypatch):
    calls = []
    monkeypatch.setattr(observability.sentry_sdk, "init", lambda **kwargs: calls.append(kwargs))

    observability.init_sentry(dsn="https://public@example.com/1", release="dev", environment="")

    assert calls[0]["environment"] is None


@override_settings(SENTRY_DSN="https://public@example.com/2", APP_VERSION="2.0.0")
def test_settings_call_sentry_with_the_app_version(monkeypatch):
    import config.settings as settings_module

    calls = []
    monkeypatch.setattr(environ.Env, "read_env", lambda *args, **kwargs: None)
    monkeypatch.setattr(observability, "init_sentry", lambda **kwargs: calls.append(kwargs))
    monkeypatch.setenv("SENTRY_DSN", "https://public@example.com/2")
    monkeypatch.setenv("SENTRY_ENVIRONMENT", "staging")
    monkeypatch.setenv("APP_VERSION", "2.0.0")

    try:
        importlib.reload(settings_module)
    finally:
        monkeypatch.undo()
        importlib.reload(settings_module)

    assert calls[-1] == {
        "dsn": "https://public@example.com/2",
        "release": "2.0.0",
        "environment": "staging",
    }
