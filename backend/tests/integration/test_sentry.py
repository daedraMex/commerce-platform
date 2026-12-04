import importlib

import environ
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
    assert options["send_default_pii"] is False
    assert {type(integration) for integration in options["integrations"]} == {
        DjangoIntegration,
        CeleryIntegration,
    }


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
