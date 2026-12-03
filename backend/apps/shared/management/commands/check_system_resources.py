"""Alert Telegram when the VPS disk or memory crosses its configured threshold.

The VPS runs this command from cron (docs/deployment.md). It reads the host
filesystem through the container's root and the host's /proc/meminfo, so no
monitoring agent or extra container is needed.
"""

import json
import shutil
import urllib.request
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

MEMINFO_PATH = Path("/proc/meminfo")
TELEGRAM_SEND_URL = "https://api.telegram.org/bot{token}/sendMessage"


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


def post_to_telegram(text, *, token, chat_id, opener=urllib.request.urlopen):
    body = json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8")
    request = urllib.request.Request(
        TELEGRAM_SEND_URL.format(token=token),
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with opener(request, timeout=10) as response:
            response.read()
    except OSError as error:
        raise CommandError(f"Telegram alert failed: {error}") from error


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

        if not problems:
            return

        message = "VPS resource alert\n" + "\n".join(problems)
        if not settings.TELEGRAM_BOT_TOKEN or not settings.TELEGRAM_CHAT_ID:
            raise CommandError(
                "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set to send alerts."
            )
        post_to_telegram(
            message,
            token=settings.TELEGRAM_BOT_TOKEN,
            chat_id=settings.TELEGRAM_CHAT_ID,
        )
        self.stdout.write(message)


def _threshold(override, configured):
    value = float(configured) if override is None else override
    if not 0 <= value <= 100:
        raise CommandError("Thresholds must be percentages between 0 and 100.")
    return value


def _line(resource, actual, threshold):
    return f"- {resource}: {actual:.1f}% used (threshold {threshold:g}%)"
