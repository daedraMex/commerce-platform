"""Alert Telegram when the VPS disk or memory crosses its configured threshold.

The VPS runs this command from cron (docs/deployment.md). It reads the host
filesystem through the container's root and the host's /proc/meminfo, so no
monitoring agent or extra container is needed.
"""

import logging
import shutil
from pathlib import Path

import sentry_sdk
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.shared.heartbeat import ping_heartbeat
from apps.shared.notifications import NotificationError, post_to_telegram

logger = logging.getLogger(__name__)

MEMINFO_PATH = Path("/proc/meminfo")


def disk_usage_percent(path="/"):
    usage = shutil.disk_usage(path)
    if usage.total == 0:
        return 0.0
    return usage.used / usage.total * 100


def memory_usage_percent(path=MEMINFO_PATH):
    total = None
    available = None
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise CommandError(f"Could not read memory information from {path}: {error}") from error
    for line in lines:
        key, _, value = line.partition(":")
        if key == "MemTotal":
            total = _kib(value)
        elif key == "MemAvailable":
            available = _kib(value)
    if not total or available is None:
        raise CommandError(f"Could not find MemTotal and MemAvailable in {path}.")
    return (total - available) / total * 100


def _kib(value):
    parts = value.split()
    if not parts:
        raise ValueError("empty memory value")
    return int(parts[0])


class Command(BaseCommand):
    help = "Post one Telegram alert when disk or memory is above its threshold."

    def add_arguments(self, parser):
        parser.add_argument(
            "--disk-threshold",
            type=float,
            help="Disk percentage above which to alert (defaults to the setting).",
        )
        parser.add_argument(
            "--memory-threshold",
            type=float,
            help="Memory percentage above which to alert (defaults to the setting).",
        )

    def handle(self, *args, disk_threshold=None, memory_threshold=None, **options):
        disk_threshold = _threshold(disk_threshold, settings.ALERT_DISK_THRESHOLD_PERCENT)
        memory_threshold = _threshold(memory_threshold, settings.ALERT_MEMORY_THRESHOLD_PERCENT)
        disk = disk_usage_percent()
        memory = memory_usage_percent()

        problems = []
        if disk > disk_threshold:
            problems.append(_line("disk", disk, disk_threshold))
        if memory > memory_threshold:
            problems.append(_line("memory", memory, memory_threshold))

        if problems:
            message = "VPS resource alert\n" + "\n".join(problems)
            if not settings.TELEGRAM_BOT_TOKEN or not settings.TELEGRAM_CHAT_ID:
                reason = "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set to send alerts."
                _report_alert_failure(reason)
                raise CommandError(reason)
            try:
                post_to_telegram(
                    message,
                    token=settings.TELEGRAM_BOT_TOKEN,
                    chat_id=settings.TELEGRAM_CHAT_ID,
                )
            except NotificationError as error:
                _report_alert_failure(str(error), token=settings.TELEGRAM_BOT_TOKEN)
                raise CommandError(str(error)) from error
            self.stdout.write(message)

        ping_heartbeat(settings.BETTER_STACK_RESOURCES_HEARTBEAT_URL)


def _report_alert_failure(reason, *, token=""):
    if token:
        reason = reason.replace(token, "[REDACTED]")
    if not settings.SENTRY_DSN:
        return
    try:
        sentry_sdk.capture_message(reason, level="error")
    except Exception:
        logger.exception("Could not report resource alert failure to Sentry")


def _threshold(override, configured):
    value = float(configured) if override is None else override
    if not 0 <= value <= 100:
        raise CommandError("Thresholds must be percentages between 0 and 100.")
    return value


def _line(resource, actual, threshold):
    return f"- {resource}: {actual:.1f}% used (threshold {threshold:g}%)"
