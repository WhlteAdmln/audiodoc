# Copyright (c) 2026 Nikolai Zelensky
"""Application helpers for API unit tests."""

from fastapi import APIRouter, FastAPI

from audiodoc.config import get_settings
from audiodoc.core.http.error_handlers import register_error_handlers
from audiodoc.document_engine.engine import DocumentEngine
from audiodoc.transcription_engine.engine import TranscriptionEngine
from audiodoc.transcription_engine.model import ModelHolder
from tests.support.core.work_queues import open_queue


def app_with_router(
    router: APIRouter, *, model_holder: ModelHolder | None = None
) -> FastAPI:
    """Build an app with the router, error handlers and both engines."""
    app = FastAPI()
    settings = get_settings()
    transcription = TranscriptionEngine(settings.transcription())
    document = DocumentEngine(settings.document())
    if model_holder is not None:
        transcription.model_holder = model_holder
    transcription.uploads = open_queue()
    document.uploads = open_queue()
    app.state.settings = settings
    app.state.transcription_engine = transcription
    app.state.document_engine = document
    register_error_handlers(app)
    app.include_router(router)
    return app
