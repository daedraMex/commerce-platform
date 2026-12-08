import importlib
import logging
import sys

import environ
import sentry_sdk
from django.apps import apps as django_apps
from django.test import override_settings
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration

from config import observability
from config.observability import SENTRY_DISABLED_MESSAGE, warn_if_sentry_disabled


def test_sentry_is_not_initialised_without_a_dsn(monkeypatch):
    calls = []
    monkeypatch.setattr(observability.sentry_sdk, "init", lambda **kwargs: calls.append(kwargs))

    assert observability.init_sentry(dsn="", release="1.0.0", environment="") is False
    assert calls == []


def _sentry_log_records(caplog):
    return [record for record in caplog.records if record.name == "config.observability"]


def test_a_missing_dsn_outside_debug_logs_one_error_line(caplog):
    caplog.set_level(logging.ERROR, logger="config.observability")

    warn_if_sentry_disabled(dsn="", debug=False)

    records = _sentry_log_records(caplog)
    assert [record.getMessage() for record in records] == [SENTRY_DISABLED_MESSAGE]
    assert records[0].levelno == logging.ERROR


def test_a_configured_dsn_does_not_log(caplog):
    caplog.set_level(logging.ERROR, logger="config.observability")

    warn_if_sentry_disabled(dsn="https://public@example.com/1", debug=False)

    assert _sentry_log_records(caplog) == []


def test_debug_mode_does_not_log_a_missing_dsn(caplog):
    caplog.set_level(logging.ERROR, logger="config.observability")

    warn_if_sentry_disabled(dsn="", debug=True)

    assert _sentry_log_records(caplog) == []


def test_the_startup_hook_logs_the_warning_in_production(settings, caplog):
    settings.DEBUG = False
    settings.SENTRY_DSN = ""
    caplog.set_level(logging.ERROR, logger="config.observability")

    django_apps.get_app_config("config").ready()

    assert [record.getMessage() for record in _sentry_log_records(caplog)] == [
        SENTRY_DISABLED_MESSAGE
    ]


def test_the_startup_hook_is_quiet_with_a_dsn(settings, caplog):
    settings.DEBUG = False
    settings.SENTRY_DSN = "https://public@example.com/1"
    caplog.set_level(logging.ERROR, logger="config.observability")

    django_apps.get_app_config("config").ready()

    assert _sentry_log_records(caplog) == []


def test_the_startup_hook_is_quiet_in_debug(settings, caplog):
    settings.DEBUG = True
    settings.SENTRY_DSN = ""
    caplog.set_level(logging.ERROR, logger="config.observability")

    django_apps.get_app_config("config").ready()

    assert _sentry_log_records(caplog) == []


def test_the_startup_hook_is_quiet_for_machine_readable_commands(settings, caplog, monkeypatch):
    settings.DEBUG = False
    settings.SENTRY_DSN = ""
    caplog.set_level(logging.ERROR, logger="config.observability")
    monkeypatch.setattr(sys, "argv", ["manage.py", "spectacular", "--format", "openapi-json"])

    django_apps.get_app_config("config").ready()

    assert _sentry_log_records(caplog) == []


def test_the_startup_hook_still_warns_for_the_deploy_check(settings, caplog, monkeypatch):
    settings.DEBUG = False
    settings.SENTRY_DSN = ""
    caplog.set_level(logging.ERROR, logger="config.observability")
    monkeypatch.setattr(sys, "argv", ["manage.py", "check"])

    django_apps.get_app_config("config").ready()

    assert [record.getMessage() for record in _sentry_log_records(caplog)] == [
        SENTRY_DISABLED_MESSAGE
    ]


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
