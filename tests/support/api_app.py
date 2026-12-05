# Copyright (c) 2026 Nikolai Zelensky
"""Application and queue helpers for API unit tests."""

import asyncio

from fastapi import APIRouter, FastAPI

from audiodoc.api.error_handlers import register_error_handlers
from audiodoc.config import get_settings
from audiodoc.core.errors import ServerBusyError
from audiodoc.core.work_queue import WorkQueue
from audiodoc.document_engine.engine import DocumentEngine
from audiodoc.transcription_engine.engine import TranscriptionEngine
from audiodoc.transcription_engine.model import ModelHolder


def app_with_router(
    router: APIRouter,
    *,
    model_holder: ModelHolder | None = None,
    document_queue: WorkQueue | None = None,
    transcription_queue: WorkQueue | None = None,
) -> FastAPI:
    """Build an app with the router, error handlers and engines with the given parts."""
    app = FastAPI()
    settings = get_settings()
    transcription = TranscriptionEngine(settings.transcription())
    document = DocumentEngine(settings.document())
    if model_holder is not None:
        transcription.model_holder = model_holder
    if document_queue is not None:
        document.queue = document_queue
    if transcription_queue is not None:
        transcription.queue = transcription_queue
    transcription.uploads = open_queue()
    document.uploads = open_queue()
    app.state.settings = settings
    app.state.transcription_engine = transcription
    app.state.document_engine = document
    register_error_handlers(app)
    app.include_router(router)
    return app


def open_queue() -> WorkQueue:
    """Return a work queue that admits one request at a time."""
    return WorkQueue(workers=1, max_waiting=0, error_factory=ServerBusyError)


def closed_queue() -> WorkQueue:
    """Return a work queue that is already shut down."""
    queue = WorkQueue(workers=1, max_waiting=0, error_factory=ServerBusyError)
    asyncio.run(queue.shutdown())
    return queue
