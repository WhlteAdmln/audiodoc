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
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from audiodoc.core.errors import AppError
from audiodoc.core.http.asgi import HTTP_RESPONSE_START, HTTP_SCOPE_TYPE
from audiodoc.core.messages import ERROR_MESSAGES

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


class UnexpectedErrorMiddleware:
    """Log an unexpected failure once and hide its implementation details.

    Starlette's outermost error middleware re-raises every exception, so the
    server logs it a second time outside the request context and without the
    filters of the root handlers. This middleware runs inside the request ID
    middleware and ends the request itself.
    """

    def __init__(self, app: ASGIApp) -> None:
        """Initialize the middleware with the downstream ASGI application.

        Args:
            app: Downstream ASGI application.
        """
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Process an ASGI request and answer an unexpected failure with 500."""
        if scope["type"] != HTTP_SCOPE_TYPE:
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracked_send(message: Message) -> None:
            """Remember that the response has started, then forward the message."""
            nonlocal response_started
            if message["type"] == HTTP_RESPONSE_START:
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except Exception:
            logger.exception("Unhandled backend exception")
            # A started response cannot be replaced; the server closes it.
            if not response_started:
                response = JSONResponse(
                    {"detail": "Internal server error", "code": "internal_error"},
                    status_code=500,
                )
                await response(scope, receive, send)


def register_error_handlers(app: FastAPI) -> None:
    """Register handlers for typed, HTTP, validation, and unexpected errors.

    The unexpected-error middleware is added here, so a middleware added later
    wraps it; add the request ID middleware after this call.
    """
    app.add_exception_handler(AppError, handle_backend_error)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_middleware(UnexpectedErrorMiddleware)
