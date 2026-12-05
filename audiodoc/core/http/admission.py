# Copyright (c) 2026 Nikolai Zelensky
"""Admit protected requests before FastAPI reads their multipart bodies."""

import hmac
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.routing import APIRoute

from audiodoc.core.keys import split_keys
from audiodoc.core.work_queue import WorkQueue

BEARER_SCHEME = "bearer"


def require_key(
    get_expected: Callable[[Request], str],
) -> Callable[..., Awaitable[None]]:
    """Return a FastAPI dependency validating Authorization: Bearer <key>."""

    async def dependency(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> None:
        """Validate the request header against the current expected key value."""
        expected = get_expected(request)
        if not expected:
            # Startup validation permits this only for explicit local development.
            return

        scheme, _, token = (authorization or "").partition(" ")
        accepted_keys = split_keys(expected)
        supplied = token.strip()
        valid = scheme.lower() == BEARER_SCHEME and any(
            hmac.compare_digest(supplied.encode("utf-8"), key.encode("utf-8"))
            for key in accepted_keys
        )

        if not valid:
            raise HTTPException(
                status_code=401,
                detail="Unauthorized",
                headers={"WWW-Authenticate": "Bearer"},
            )

    return dependency


def admitted_router(
    get_expected: Callable[[Request], str],
    get_uploads: Callable[[Request], WorkQueue],
) -> APIRouter:
    """Create a router that checks the key and reserves an upload slot first.

    FastAPI reads the whole request body before it runs route dependencies, so
    the key check and the upload limit run in the route handler instead. A
    request without a valid key is rejected before its body is read, and a
    request that finds every upload slot taken is rejected as busy. The key
    dependency stays on the router so OpenAPI still documents the header.

    Args:
        get_expected: Reads the accepted keys for a request.
        get_uploads: Returns the queue that bounds the requests in flight.

    Returns:
        A router whose routes admit requests before reading their bodies.
    """
    check_key = require_key(get_expected)

    class _AdmittedRoute(APIRoute):
        """Route that admits a request before the body is parsed."""

        def get_route_handler(
            self,
        ) -> Callable[[Request], Coroutine[Any, Any, Response]]:
            """Wrap the FastAPI handler with the key check and the upload slot."""
            handle = super().get_route_handler()

            async def admit_then_handle(request: Request) -> Response:
                """Check the key and take an upload slot, then read the body."""
                await check_key(request, request.headers.get("authorization"))
                async with get_uploads(request).slot():
                    return await handle(request)

            return admit_then_handle

    return APIRouter(route_class=_AdmittedRoute, dependencies=[Depends(check_key)])
