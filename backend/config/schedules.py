"""Celery schedules with a timezone that does not follow the app-wide setting."""

from functools import cached_property
from zoneinfo import ZoneInfo

from celery.schedules import crontab

MEXICO_CITY = ZoneInfo("America/Mexico_City")


class MexicoCityCrontab(crontab):
    """A crontab whose fields are always evaluated in America/Mexico_City.

    Celery otherwise evaluates a crontab in ``CELERY_TIMEZONE`` (or Django's
    ``TIME_ZONE`` through ``USE_TZ``), so a deploy that changes either would move
    the daily backup. Converting every datetime used for comparison pins the run
    at 03:00 Mexico City regardless of those settings.
    """

    @cached_property
    def tz(self):
        return MEXICO_CITY

    def maybe_make_aware(self, dt, naive_as_utc=True):
        return super().maybe_make_aware(dt, naive_as_utc=naive_as_utc).astimezone(MEXICO_CITY)


def daily_mexico_city_backup():
    return MexicoCityCrontab(hour=3, minute=0)
