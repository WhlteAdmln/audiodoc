# Copyright (c) 2026 Nikolai Zelensky
"""Transcription engine application helpers for router unit tests."""

from pathlib import Path
from tempfile import gettempdir

from fastapi import APIRouter, FastAPI

from audiodoc.core.http.error_handlers import register_error_handlers
from audiodoc.core.work_queue import WorkQueue
from audiodoc.transcription_engine.config import TranscriptionConfig
from audiodoc.transcription_engine.engine import TranscriptionEngine
from audiodoc.transcription_engine.model import ModelHolder
from tests.support.core.work_queues import open_queue
from tests.support.transcription_engine.transcription_config import (
    transcription_config,
)


def app_with_router(
    router: APIRouter,
    *,
    config: TranscriptionConfig | None = None,
    model_holder: ModelHolder | None = None,
    queue: WorkQueue | None = None,
) -> FastAPI:
    """Build an app with the router, error handlers and a transcription engine."""
    app = FastAPI()
    engine = TranscriptionEngine(config or transcription_config(Path(gettempdir())))
    if model_holder is not None:
        engine.model_holder = model_holder
    if queue is not None:
        engine.queue = queue
    engine.uploads = open_queue()
    app.state.transcription_engine = engine
    register_error_handlers(app)
    app.include_router(router)
    return app
