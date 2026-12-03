import importlib

import environ
import pytest
from django.core.exceptions import ImproperlyConfigured


@pytest.fixture
def settings_module(monkeypatch):
    import config.settings as module

    # Ignore the developer's own .env so the test controls LABEL_WHATSAPP_NUMBER.
    monkeypatch.setattr(environ.Env, "read_env", lambda *args, **kwargs: None)
    yield module
    monkeypatch.undo()
    importlib.reload(module)


def test_the_shared_label_number_is_stored_as_digits_only(settings_module, monkeypatch):
    monkeypatch.setenv("LABEL_WHATSAPP_NUMBER", "+52 1 55 1234 5678")

    module = importlib.reload(settings_module)

    assert module.LABEL_WHATSAPP_NUMBER == "5215512345678"


def test_a_missing_shared_label_number_stays_empty(settings_module, monkeypatch):
    monkeypatch.delenv("LABEL_WHATSAPP_NUMBER", raising=False)

    module = importlib.reload(settings_module)

    assert module.LABEL_WHATSAPP_NUMBER == ""


@pytest.mark.parametrize("value", ["55 1234", "0123456789", "1234567890123456", "abc"])
def test_a_malformed_shared_label_number_stops_the_boot(settings_module, monkeypatch, value):
    monkeypatch.setenv("LABEL_WHATSAPP_NUMBER", value)

    with pytest.raises(ImproperlyConfigured, match="LABEL_WHATSAPP_NUMBER"):
        importlib.reload(settings_module)


def test_a_missing_label_host_stays_empty(settings_module, monkeypatch):
    monkeypatch.delenv("LABEL_HOST", raising=False)

    module = importlib.reload(settings_module)

    assert module.LABEL_HOST == ""


def test_a_label_host_covered_by_allowed_hosts_starts(settings_module, monkeypatch):
    monkeypatch.setenv("LABEL_HOST", "q.berlekgroup.com")
    monkeypatch.setenv("ALLOWED_HOSTS", "api.berlekgroup.com,q.berlekgroup.com")

    module = importlib.reload(settings_module)

    assert module.LABEL_HOST == "q.berlekgroup.com"


def test_a_label_host_is_matched_ignoring_case_and_port(settings_module, monkeypatch):
    monkeypatch.setenv("LABEL_HOST", "Q.BerlekGroup.com:443")
    monkeypatch.setenv("ALLOWED_HOSTS", "q.berlekgroup.com")

    module = importlib.reload(settings_module)

    assert module.LABEL_HOST == "Q.BerlekGroup.com:443"


def test_a_label_host_outside_allowed_hosts_stops_the_boot(settings_module, monkeypatch):
    monkeypatch.setenv("LABEL_HOST", "q.berlekgroup.com")
    monkeypatch.setenv("ALLOWED_HOSTS", "api.berlekgroup.com")

    with pytest.raises(ImproperlyConfigured, match="LABEL_HOST"):
        importlib.reload(settings_module)
