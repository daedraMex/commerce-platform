import json
import logging
import sys

from django.conf import settings
from django.test import RequestFactory

from config.logging import JSONFormatter


def make_record(message="photo processed", args=(), *, exc_info=None):
    return logging.LogRecord(
        name="apps.photos",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg=message,
        args=args,
        exc_info=exc_info,
    )


def test_a_record_is_one_valid_json_line():
    record = make_record("photo %s processed", ("abc",))
    record.store_id = 7
    record.submission_id = 9

    output = JSONFormatter().format(record)

    assert "\n" not in output
    data = json.loads(output)
    assert data["level"] == "INFO"
    assert data["logger"] == "apps.photos"
    assert data["message"] == "photo abc processed"
    assert data["extra"] == {"store_id": 7, "submission_id": 9}
    assert "args" not in data
    assert "exc_info" not in data


def test_sensitive_extra_keys_are_redacted():
    record = make_record()
    record.password = "hunter2"
    record.telegram_bot_token = "bot-secret"
    record.customer_email = "owner@example.com"
    record.store_id = 3

    data = json.loads(JSONFormatter().format(record))

    assert data["extra"] == {
        "password": "***",
        "telegram_bot_token": "***",
        "customer_email": "***",
        "store_id": 3,
    }


def test_a_4xx_request_log_never_writes_the_query_string():
    request = RequestFactory().get("/api/v1/orders/?email=owner@example.com")
    record = logging.LogRecord(
        name="django.request",
        level=logging.WARNING,
        pathname=__file__,
        lineno=10,
        msg="Not Found: %s",
        args=(request.path,),
        exc_info=None,
    )
    record.request = request
    record.status_code = 404

    output = JSONFormatter().format(record)

    assert "owner@example.com" not in output
    assert "email=" not in output
    assert "GET /api/v1/orders/" in output
    assert json.loads(output)["extra"]["status_code"] == 404


def test_an_exception_is_rendered_as_a_string():
    try:
        raise ZeroDivisionError("boom")
    except ZeroDivisionError:
        record = make_record(exc_info=sys.exc_info())

    data = json.loads(JSONFormatter().format(record))

    assert "ZeroDivisionError" in data["exception"]


def test_multiline_messages_stay_on_one_json_line():
    record = make_record("first line\nsecond line")

    output = JSONFormatter().format(record)

    assert output.count("\n") == 0
    assert json.loads(output)["message"] == "first line\nsecond line"


def test_django_logs_through_the_single_json_console_handler():
    handler = settings.LOGGING["handlers"]["console"]
    formatter = settings.LOGGING["formatters"]["json"]

    assert handler["formatter"] == "json"
    assert handler["stream"] == "ext://sys.stdout"
    assert formatter["()"] == "config.logging.JSONFormatter"
    assert list(settings.LOGGING["formatters"]) == ["json"]
    assert settings.CELERY_WORKER_HIJACK_ROOT_LOGGER is False


def test_celery_does_not_install_a_text_handler_on_the_root_logger():
    from config.celery import app

    root = logging.getLogger()
    saved_handlers = list(root.handlers)
    saved_level = root.level
    celery_loggers = [
        logging.getLogger(name) for name in ("celery", "celery.task", "celery.redirected")
    ]
    saved_celery = [(logger, list(logger.handlers), logger.propagate) for logger in celery_loggers]
    saved_setup = app.log.already_setup
    try:
        app.log.already_setup = False
        app.log.setup_logging_subsystem(loglevel=logging.INFO)

        offenders = [
            handler
            for handler in root.handlers
            if not type(handler).__module__.startswith("_pytest")
            and not isinstance(handler.formatter, JSONFormatter)
        ]
        assert offenders == []
    finally:
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)
        for logger, handlers, propagate in saved_celery:
            logger.handlers[:] = handlers
            logger.propagate = propagate
        app.log.already_setup = saved_setup
