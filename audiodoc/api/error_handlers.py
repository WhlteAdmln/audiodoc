# Copyright (c) 2026 Nikolai Zelensky
"""Translate backend and unexpected exceptions into safe HTTP responses."""

import logging
from typing import cast

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.utils import is_body_allowed_for_status_code
from starlette.exceptions import HTTPException

from audiodoc.errors.base import AppError
from audiodoc.errors.messages import ERROR_MESSAGES

logger = logging.getLogger(__name__)

_HTTP_ERROR_CODES: dict[int, str] = {
    401: "unauthorized",
    404: "not_found",
    405: "method_not_allowed",
}
_GENERIC_HTTP_ERROR_CODE = "http_error"


async def handle_backend_error(
    _request: Request,
    error: Exception,
) -> JSONResponse:
    """Return the public error message, code, status, and optional headers."""
    app_error = cast("AppError", error)
    return JSONResponse(
        {"detail": app_error.public_message, "code": app_error.code},
        status_code=app_error.status_code,
        headers=app_error.headers,
    )


async def handle_http_error(request: Request, error: Exception) -> Response:
    """Add a machine-readable code to every HTTP error that has a body."""
    http_error = cast("HTTPException", error)
    if not is_body_allowed_for_status_code(http_error.status_code):
        return await http_exception_handler(request, http_error)
    code = _HTTP_ERROR_CODES.get(http_error.status_code, _GENERIC_HTTP_ERROR_CODE)
    return JSONResponse(
        {"detail": http_error.detail, "code": code},
        status_code=http_error.status_code,
        headers=http_error.headers,
    )


def handle_validation_error(
    _request: Request,
    _error: Exception,
) -> JSONResponse:
    """Return a generic request validation error with its machine-readable code."""
    return JSONResponse(
        {"detail": ERROR_MESSAGES["invalid_request"], "code": "invalid_request"},
        status_code=422,
    )


async def handle_unexpected_error(
    _request: Request,
    error: Exception,
) -> JSONResponse:
    """Log an unexpected failure and hide its implementation details."""
    logger.error(
        "Unhandled backend exception",
        exc_info=(type(error), error, error.__traceback__),
    )
    return JSONResponse(
        {"detail": "Internal server error", "code": "internal_error"},
        status_code=500,
    )


def register_error_handlers(app: FastAPI) -> None:
    """Register handlers for typed, HTTP, validation, and unexpected errors."""
    app.add_exception_handler(AppError, handle_backend_error)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
