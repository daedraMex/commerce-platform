"""Sentry error tracking for Django and Celery (ADR-0037)."""

import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration

# sentry-sdk 3 replaced send_default_pii with data_collection, whose defaults collect
# user identity and request bodies. Every personal-data category is switched off
# explicitly: login bodies carry passwords, URLs and SQL parameters carry emails,
# and frame variables or task arguments can hold either.
NO_PERSONAL_DATA = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_bodies": [],
    "url_query_params": {"mode": "off"},
    "stack_frame_variables": False,
    "database_query_data": False,
    "queues": False,
}


def init_sentry(*, dsn, release, environment, sentry_init=None):
    """Initialise Sentry with PII off. An empty DSN leaves it disabled."""
    if not dsn:
        return False

    (sentry_init or sentry_sdk.init)(
        dsn=dsn,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        data_collection=NO_PERSONAL_DATA,
        release=release,
        environment=environment or None,
    )
    return True
