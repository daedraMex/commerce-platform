"""Sentry error tracking for Django and Celery (ADR-0037)."""

import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration


def init_sentry(*, dsn, release, environment, sentry_init=None):
    """Initialise Sentry with PII off. An empty DSN leaves it disabled."""
    if not dsn:
        return False

    (sentry_init or sentry_sdk.init)(
        dsn=dsn,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        send_default_pii=False,
        release=release,
        environment=environment or None,
    )
    return True
