# Copyright (c) 2026 Nikolai Zelensky
"""FastAPI dependencies that hand the document engine resources to its routes."""

from typing import cast

from fastapi import Request

from audiodoc.core.work_queue import WorkQueue
from audiodoc.document_engine.engine import DocumentEngine


def get_engine(request: Request) -> DocumentEngine:
    """Return the document engine owned by the request application."""
    return cast("DocumentEngine", request.app.state.document_engine)


def get_queue(request: Request) -> WorkQueue:
    """Return the work queue of the document engine of the application."""
    return get_engine(request).queue


def get_uploads(request: Request) -> WorkQueue:
    """Return the queue that bounds document requests in flight."""
    return get_engine(request).uploads
