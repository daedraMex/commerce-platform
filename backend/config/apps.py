"""Project-level startup wiring that does not belong to a business module."""

import sys
from pathlib import Path

from django.apps import AppConfig
from django.conf import settings

from config.observability import warn_if_sentry_disabled

# Alongside logging, these commands write machine-readable data to stdout, so a startup
# line in front of the payload would corrupt their output (for example the OpenAPI schema
# that `spectacular` prints). Other commands, including `check`, still warn.
_DATA_COMMANDS = {
    "diffsettings",
    "dumpdata",
    "generateschema",
    "inspectdb",
    "spectacular",
    "sqlflush",
    "sqlmigrate",
    "sqlsequencereset",
}


def _writes_machine_readable_stdout():
    if not sys.argv:
        return False
    if Path(sys.argv[0]).name not in {"manage.py", "django-admin", "django-admin.py"}:
        return False
    return len(sys.argv) > 1 and sys.argv[1] in _DATA_COMMANDS


class PlatformConfig(AppConfig):
    name = "config"

    def ready(self):
        if _writes_machine_readable_stdout():
            return
        warn_if_sentry_disabled(dsn=settings.SENTRY_DSN, debug=settings.DEBUG)
