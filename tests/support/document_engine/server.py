# Copyright (c) 2026 Nikolai Zelensky
"""Live document engine server fixture for document engine tests."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import pytest
from fastapi import FastAPI

from audiodoc.core.http.error_handlers import register_error_handlers
from audiodoc.document_engine.engine import DocumentEngine
from audiodoc.document_engine.http.router import router
from tests.support.core.server import serving
from tests.support.document_engine.document_config import document_config

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator


def _document_application() -> FastAPI:
    """Create an app that runs the document engine behind its router."""
    engine = DocumentEngine(document_config())

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await engine.startup()
        try:
            yield
        finally:
            await engine.shutdown()

    app = FastAPI(lifespan=lifespan)
    app.state.document_engine = engine
    register_error_handlers(app)
    app.include_router(router)
    return app


@pytest.fixture(name="document_url")
def fixture_document_url() -> Iterator[str]:
    """Run the document engine on an isolated loopback port and yield its URL."""
    with serving(_document_application()) as base_url:
        yield base_url
