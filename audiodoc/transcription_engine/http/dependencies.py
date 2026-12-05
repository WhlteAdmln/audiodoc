# Copyright (c) 2026 Nikolai Zelensky
"""FastAPI dependencies that hand the transcription engine resources to its routes."""

from typing import cast

from fastapi import Request

from audiodoc.core.work_queue import WorkQueue
from audiodoc.transcription_engine.config import TranscriptionConfig
from audiodoc.transcription_engine.engine import TranscriptionEngine
from audiodoc.transcription_engine.model import ModelHolder


def get_engine(request: Request) -> TranscriptionEngine:
    """Return the transcription engine owned by the request application."""
    return cast("TranscriptionEngine", request.app.state.transcription_engine)


def get_config(request: Request) -> TranscriptionConfig:
    """Return the config of the transcription engine of the application."""
    return get_engine(request).config


def get_model_holder(request: Request) -> ModelHolder:
    """Return the model holder of the transcription engine of the application."""
    return get_engine(request).model_holder


def get_queue(request: Request) -> WorkQueue:
    """Return the work queue of the transcription engine of the application."""
    return get_engine(request).queue


def get_uploads(request: Request) -> WorkQueue:
    """Return the queue that bounds transcription requests in flight."""
    return get_engine(request).uploads
