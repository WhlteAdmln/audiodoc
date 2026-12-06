# Copyright (c) 2026 Nikolai Zelensky
"""Document engine application helpers for router unit tests."""

from fastapi import APIRouter, FastAPI

from audiodoc.core.http.error_handlers import register_error_handlers
from audiodoc.core.work_queue import WorkQueue
from audiodoc.document_engine.engine import DocumentEngine
from tests.support.core.work_queues import open_queue
from tests.support.document_engine.document_config import document_config


def app_with_router(router: APIRouter, *, queue: WorkQueue | None = None) -> FastAPI:
    """Build an app with the router, error handlers and a document engine."""
    app = FastAPI()
    engine = DocumentEngine(document_config())
    if queue is not None:
        engine.queue = queue
    engine.uploads = open_queue()
    app.state.document_engine = engine
    register_error_handlers(app)
    app.include_router(router)
    return app
