# Copyright (c) 2026 Nikolai Zelensky
"""Admit protected requests before FastAPI reads their multipart bodies."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.routing import APIRoute

from audiodoc.api.auth import require_key
from audiodoc.common.work_queue import WorkQueue
from audiodoc.config import Settings


def admitted_router(
    get_expected: Callable[[Settings], str],
    get_uploads: Callable[[Request], WorkQueue],
) -> APIRouter:
    """Create a router that checks the key and reserves an upload slot first.

    FastAPI reads the whole request body before it runs route dependencies, so
    the key check and the upload limit run in the route handler instead. A
    request without a valid key is rejected before its body is read, and a
    request that finds every upload slot taken is rejected as busy. The key
    dependency stays on the router so OpenAPI still documents the header.

    Args:
        get_expected: Chooses the accepted keys from the application settings.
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
