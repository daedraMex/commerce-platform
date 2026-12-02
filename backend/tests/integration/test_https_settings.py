import importlib
import os
import subprocess
import sys
from pathlib import Path

import environ
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]


@pytest.fixture
def settings_module(monkeypatch):
    import config.settings as module

    # Ignore the developer's own .env so the test controls DEBUG and the overrides.
    monkeypatch.setattr(environ.Env, "read_env", lambda *args, **kwargs: None)
    yield module
    monkeypatch.undo()
    importlib.reload(module)


def test_https_is_on_by_default_when_debug_is_off(settings_module, monkeypatch):
    monkeypatch.setenv("DEBUG", "False")
    for name in (
        "SECURE_SSL_REDIRECT",
        "SESSION_COOKIE_SECURE",
        "CSRF_COOKIE_SECURE",
        "SECURE_HSTS_SECONDS",
        "SECURE_HSTS_INCLUDE_SUBDOMAINS",
    ):
        monkeypatch.delenv(name, raising=False)

    module = importlib.reload(settings_module)

    assert module.SECURE_SSL_REDIRECT is True
    assert module.SESSION_COOKIE_SECURE is True
    assert module.CSRF_COOKIE_SECURE is True
    assert module.SECURE_HSTS_SECONDS == 31536000
    assert module.SECURE_HSTS_INCLUDE_SUBDOMAINS is True
    assert module.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")


def test_https_is_off_by_default_in_local_development(settings_module, monkeypatch):
    monkeypatch.setenv("DEBUG", "True")
    monkeypatch.delenv("SECURE_SSL_REDIRECT", raising=False)
    monkeypatch.delenv("SECURE_HSTS_SECONDS", raising=False)

    module = importlib.reload(settings_module)

    assert module.SECURE_SSL_REDIRECT is False
    assert module.SECURE_HSTS_SECONDS == 0


def test_each_https_value_can_be_overridden(settings_module, monkeypatch):
    monkeypatch.setenv("DEBUG", "False")
    monkeypatch.setenv("SECURE_SSL_REDIRECT", "False")
    monkeypatch.setenv("SECURE_HSTS_SECONDS", "60")
    monkeypatch.setenv(
        "CSRF_TRUSTED_ORIGINS", "https://api.berlekgroup.com,https://consola.berlekgroup.com"
    )

    module = importlib.reload(settings_module)

    assert module.SECURE_SSL_REDIRECT is False
    assert module.SECURE_HSTS_SECONDS == 60
    assert module.CSRF_TRUSTED_ORIGINS == [
        "https://api.berlekgroup.com",
        "https://consola.berlekgroup.com",
    ]


@pytest.mark.django_db
def test_plain_http_is_redirected_to_https(client, settings):
    settings.SECURE_SSL_REDIRECT = True

    response = client.get("/api/v1/auth/token/")

    assert response.status_code == 301
    assert response.url == "https://testserver/api/v1/auth/token/"


@pytest.mark.django_db
def test_a_request_traefik_forwarded_over_https_is_not_redirected_again(client, settings):
    settings.SECURE_SSL_REDIRECT = True

    response = client.get("/api/v1/health/live/", HTTP_X_FORWARDED_PROTO="https")

    assert response.status_code == 200


@pytest.mark.django_db
def test_container_healthchecks_over_plain_http_are_not_redirected(client, settings):
    settings.SECURE_SSL_REDIRECT = True

    response = client.get("/api/v1/health/live/")

    assert response.status_code == 200


def test_the_deploy_check_is_clean_with_a_production_configuration():
    env = {
        **os.environ,
        "DEBUG": "False",
        "SECRET_KEY": "deploy-check-only-not-a-real-secret-0123456789abcdefghijklmn",
        "ALLOWED_HOSTS": "api.example.com",
        "CSRF_TRUSTED_ORIGINS": "https://api.example.com",
    }
    for name in ("SECURE_SSL_REDIRECT", "SECURE_HSTS_SECONDS", "SESSION_COOKIE_SECURE"):
        env.pop(name, None)

    result = subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "WARNING"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
