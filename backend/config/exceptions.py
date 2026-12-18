"""RFC 9457 problem details for every API error (ADR-0014)."""

import logging
from http import HTTPStatus

from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler, set_rollback

from apps.catalog.services import (
    InvalidImageOrder,
    LabelCodeNotAllowed,
    ProductImageConflict,
    ProductImageNotFound,
    StoreMismatch,
    VariantNotFound,
)
from apps.catalog.staff import CategoryNameTaken, CategorySkuCodeTaken, SupplierNameReserved
from apps.photos.domain.errors import (
    AttemptsExhausted,
    CannotApply,
    CannotChangeGroupLinks,
    CannotDiscard,
    CannotMarkFailed,
    CannotMarkReady,
    CannotRedo,
    CannotRemove,
    CannotStartProcessing,
    ConcurrentModification,
    DuplicateIdempotencyKey,
    IdempotencyConflict,
    ImageTooLarge,
    InvalidImage,
    InvalidSubmissionTarget,
    RedoExhausted,
    TooManyPixels,
)
from apps.printing.domain.errors import (
    AgentTokenInvalid,
    InvalidPrinterRole,
    InvalidPrintJob,
    PrintJobNotClaimed,
    PrintJobNotPending,
    PrintJobResultConflict,
)
from apps.shared.domain.exceptions import (
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    StoreHeaderInvalidError,
    StoreHeaderMissingError,
    StoreNotFoundError,
)

logger = logging.getLogger(__name__)

PROBLEM_DETAILS_FIELDS = frozenset({"type", "title", "status", "detail", "code"})

INTERNAL_ERROR_DETAIL = "An unexpected error occurred."

DOMAIN_ERROR_STATUS = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
    StoreHeaderMissingError: status.HTTP_400_BAD_REQUEST,
    StoreHeaderInvalidError: status.HTTP_400_BAD_REQUEST,
    StoreNotFoundError: status.HTTP_400_BAD_REQUEST,
    SupplierNameReserved: status.HTTP_400_BAD_REQUEST,
    CategorySkuCodeTaken: status.HTTP_400_BAD_REQUEST,
    CategoryNameTaken: status.HTTP_400_BAD_REQUEST,
    StoreMismatch: status.HTTP_404_NOT_FOUND,
    ProductImageNotFound: status.HTTP_404_NOT_FOUND,
    VariantNotFound: status.HTTP_404_NOT_FOUND,
    ProductImageConflict: status.HTTP_409_CONFLICT,
    InvalidImageOrder: status.HTTP_400_BAD_REQUEST,
    LabelCodeNotAllowed: status.HTTP_409_CONFLICT,
    IdempotencyConflict: status.HTTP_409_CONFLICT,
    DuplicateIdempotencyKey: status.HTTP_409_CONFLICT,
    InvalidSubmissionTarget: status.HTTP_400_BAD_REQUEST,
    InvalidImage: status.HTTP_400_BAD_REQUEST,
    ImageTooLarge: status.HTTP_400_BAD_REQUEST,
    TooManyPixels: status.HTTP_400_BAD_REQUEST,
    CannotStartProcessing: status.HTTP_409_CONFLICT,
    AttemptsExhausted: status.HTTP_409_CONFLICT,
    CannotMarkReady: status.HTTP_409_CONFLICT,
    CannotMarkFailed: status.HTTP_409_CONFLICT,
    CannotRedo: status.HTTP_409_CONFLICT,
    RedoExhausted: status.HTTP_409_CONFLICT,
    CannotApply: status.HTTP_409_CONFLICT,
    CannotChangeGroupLinks: status.HTTP_409_CONFLICT,
    CannotRemove: status.HTTP_409_CONFLICT,
    CannotDiscard: status.HTTP_409_CONFLICT,
    ConcurrentModification: status.HTTP_409_CONFLICT,
    AgentTokenInvalid: status.HTTP_401_UNAUTHORIZED,
    InvalidPrintJob: status.HTTP_400_BAD_REQUEST,
    InvalidPrinterRole: status.HTTP_400_BAD_REQUEST,
    PrintJobNotPending: status.HTTP_409_CONFLICT,
    PrintJobNotClaimed: status.HTTP_409_CONFLICT,
    PrintJobResultConflict: status.HTTP_409_CONFLICT,
}

CODE_BY_STATUS = {
    status.HTTP_400_BAD_REQUEST: "validation_error",
    status.HTTP_401_UNAUTHORIZED: "not_authenticated",
    status.HTTP_403_FORBIDDEN: "permission_denied",
    status.HTTP_404_NOT_FOUND: "not_found",
}

CODE_OVERRIDES = {
    "authentication_failed": "token_invalid",
    "invalid": "validation_error",
    "token_not_valid": "token_invalid",
}


def problem_details_exception_handler(exc, context):
    if isinstance(exc, DomainError):
        domain_status = _domain_error_status(exc)
        if domain_status is not None:
            return problem_details_response(domain_status, code=exc.code, detail=exc.message)

        _log_exception("Unmapped domain error", exc)
        set_rollback()
        return _internal_error()

    response = exception_handler(exc, context)
    if response is None:
        _log_exception("Unhandled API exception", exc)
        set_rollback()
        return _internal_error()

    headers = _headers_from(response)
    if isinstance(exc, exceptions.ValidationError):
        return problem_details_response(
            response.status_code,
            code=_code_for(exc, response.status_code),
            detail="Validation failed.",
            errors=_validation_errors(exc.detail),
            headers=headers,
        )

    return problem_details_response(
        response.status_code,
        code=_code_for(exc, response.status_code),
        detail=_detail_from(response.data),
        headers=headers,
    )


def _domain_error_status(exc):
    for error_class in type(exc).__mro__:
        if error_class in DOMAIN_ERROR_STATUS:
            return DOMAIN_ERROR_STATUS[error_class]
    return None


def _code_for(exc, status_code):
    default_code = getattr(exc, "default_code", None)
    if default_code is not None:
        return CODE_OVERRIDES.get(default_code, default_code)
    return CODE_BY_STATUS.get(status_code, "internal_error")


def _headers_from(response):
    return {key: value for key, value in response.headers.items() if key.lower() != "content-type"}


def _log_exception(message, exc):
    logger.error(message, exc_info=(type(exc), exc, exc.__traceback__))


def _internal_error():
    return problem_details_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="internal_error",
        detail=INTERNAL_ERROR_DETAIL,
    )


def _detail_from(data):
    if isinstance(data, dict) and "detail" in data:
        return str(data["detail"])
    if isinstance(data, list):
        return "; ".join(str(item) for item in data)
    return str(data)


def _validation_errors(detail, field=None):
    if isinstance(detail, dict):
        for key, value in detail.items():
            child_field = key if field is None else f"{field}.{key}"
            yield from _validation_errors(value, child_field)
    elif isinstance(detail, (list, tuple)):
        for item in detail:
            yield from _validation_errors(item, field)
    else:
        yield {
            "field": field or "non_field_errors",
            "code": getattr(detail, "code", "invalid"),
            "detail": str(detail),
        }


def problem_details_response(
    status_code, *, code, detail, errors=None, headers=None, extensions=None
):
    body = {
        "type": "about:blank",
        "title": _title_for(status_code),
        "status": status_code,
        "detail": detail,
        "code": code,
    }
    if errors is not None:
        body["errors"] = list(errors)
    if extensions is not None:
        reserved = PROBLEM_DETAILS_FIELDS.intersection(extensions)
        if reserved:
            raise ValueError(f"Extensions cannot override {sorted(reserved)}.")
        body.update(extensions)
    return Response(
        body,
        status=status_code,
        headers=headers,
        content_type="application/problem+json",
    )


def _title_for(status_code):
    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return "Error"
