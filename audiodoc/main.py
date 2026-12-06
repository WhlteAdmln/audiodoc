# Copyright (c) 2026 Nikolai Zelensky
"""FastAPI application factory and application lifecycle."""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from audiodoc.api import register_routes
from audiodoc.api.auth import check_security_settings
from audiodoc.api.middleware import BodySizeLimitMiddleware
from audiodoc.api.request_id import RequestIdMiddleware
from audiodoc.config import Settings, get_settings
from audiodoc.core.http.error_handlers import register_error_handlers
from audiodoc.document_engine.engine import DocumentEngine
from audiodoc.document_engine.limits import MAX_DOCUMENT_SIZE
from audiodoc.logging_setup import configure_logging, split_secrets
from audiodoc.transcription_engine.engine import TranscriptionEngine

# Increment this on every breaking API change.
API_VERSION = "1"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Validate access configuration and initialize storage and Whisper."""
    configured_settings: Settings = _app.state.settings
    transcription: TranscriptionEngine = _app.state.transcription_engine
    document: DocumentEngine = _app.state.document_engine
    configure_logging(
        configured_settings.LOG_LEVEL,
        split_secrets(
            configured_settings.AUDIODOC_AUDIO_KEY,
            configured_settings.AUDIODOC_DOCUMENT_KEY,
        ),
    )
    os.umask(0o077)
    check_security_settings(configured_settings)
    await transcription.startup()
    await document.startup()
    try:
        yield
    finally:
        await asyncio.gather(transcription.shutdown(), document.shutdown())


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create a FastAPI application using the supplied configuration.

    Args:
        settings: Application configuration; process settings are used by default.

    Returns:
        A configured FastAPI application.
    """
    configured_settings = get_settings() if settings is None else settings
    docs_enabled = configured_settings.ENABLE_DOCS
    app = FastAPI(
        title="audiodoc",
        version=API_VERSION,
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    transcription = TranscriptionEngine(configured_settings.transcription())
    app.state.settings = configured_settings
    app.state.transcription_engine = transcription
    app.state.document_engine = DocumentEngine(configured_settings.document())
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_body_size=max(MAX_DOCUMENT_SIZE, transcription.config.limits.max_size)
        + 1024 * 1024,
    )
    # Inside the request ID middleware, so an unexpected error is logged with it.
    register_error_handlers(app)
    # Keep request ID outermost so even early body-size rejections carry it.
    app.add_middleware(RequestIdMiddleware)
    register_routes(app)
    return app
