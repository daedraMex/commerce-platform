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
