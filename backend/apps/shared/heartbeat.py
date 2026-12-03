"""Ping a Better Stack dead-man's-switch heartbeat after a scheduled job runs."""

import logging
import urllib.request

HEARTBEAT_TIMEOUT_SECONDS = 10

logger = logging.getLogger(__name__)


def ping_heartbeat(url, *, opener=urllib.request.urlopen):
    """Ping ``url``; an empty URL is skipped and a failed ping is logged, never raised."""
    if not url:
        return False

    try:
        request = urllib.request.Request(url, method="GET")
        with opener(request, timeout=HEARTBEAT_TIMEOUT_SECONDS) as response:
            response.read()
    except (OSError, ValueError) as error:
        # The URL carries the heartbeat token, so log only the error type; a traceback
        # or error message could echo the URL back into the logs and Sentry.
        logger.warning("Heartbeat ping failed", extra={"error": type(error).__name__})
        return False
    return True
