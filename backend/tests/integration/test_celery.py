from datetime import UTC, datetime

import pytest
from celery import Celery
from django.conf import settings

from config.celery import app
from config.schedules import MexicoCityCrontab


def test_celery_uses_the_redis_url_for_broker():
    assert app.conf.broker_url == settings.REDIS_URL


def test_celery_ignores_task_results():
    assert settings.CELERY_TASK_IGNORE_RESULT is True
    assert app.conf.task_ignore_result is True
    assert app.conf.result_backend is None


@pytest.mark.no_celery_eager
def test_celery_defaults_to_not_eager():
    assert settings.CELERY_TASK_ALWAYS_EAGER is False
    assert app.conf.task_always_eager is False


def test_celery_runs_eagerly_during_tests():
    assert settings.CELERY_TASK_ALWAYS_EAGER is True
    assert app.conf.task_always_eager is True
    assert app.conf.task_eager_propagates is True


def test_celery_discovers_tasks_from_installed_apps():
    app.loader.import_default_modules()

    assert "apps.health.tasks.smoke" in app.tasks


def test_smoke_task_runs_inline():
    from apps.health.tasks import smoke

    result = smoke.delay()

    assert result.get() == "ok"


def test_the_daily_backup_is_a_platform_task_at_three_in_mexico_city():
    entry = settings.CELERY_BEAT_SCHEDULE["daily-database-backup"]

    assert entry["task"] == "apps.shared.tasks.backup_database"
    assert isinstance(entry["schedule"], MexicoCityCrontab)
    assert entry["schedule"].hour == {3}
    assert entry["schedule"].minute == {0}


def test_the_daily_backup_fires_at_0300_mexico_city_whatever_the_app_timezone():
    last_run = datetime(2026, 12, 6, 9, 0, tzinfo=UTC)  # 03:00 America/Mexico_City

    for app_timezone in ("UTC", "Asia/Tokyo", "America/New_York"):
        test_app = Celery("schedule-test")
        test_app.conf.timezone = app_timezone
        schedule = MexicoCityCrontab(hour=3, minute=0, app=test_app)

        schedule.nowfun = lambda: datetime(2026, 12, 7, 8, 59, tzinfo=UTC)
        assert schedule.is_due(last_run).is_due is False

        schedule.nowfun = lambda: datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
        assert schedule.is_due(last_run).is_due is True
