# Copyright (c) 2026 Nikolai Zelensky
"""Shared FastAPI dependencies for application resources."""

from typing import cast

from fastapi import Request

from audiodoc.config import Settings
from audiodoc.core.work_queue import WorkQueue
from audiodoc.document_engine.engine import DocumentEngine
from audiodoc.document_engine.native_tools import NativeToolsProbe
from audiodoc.transcription_engine.engine import TranscriptionEngine
from audiodoc.transcription_engine.model import ModelHolder


def get_app_settings(request: Request) -> Settings:
    """Return the settings the request application was created with."""
    return cast("Settings", request.app.state.settings)


def _transcription_engine(request: Request) -> TranscriptionEngine:
    """Return the transcription engine owned by the request application."""
    return cast("TranscriptionEngine", request.app.state.transcription_engine)


def _document_engine(request: Request) -> DocumentEngine:
    """Return the document engine owned by the request application."""
    return cast("DocumentEngine", request.app.state.document_engine)


def get_model_holder(request: Request) -> ModelHolder:
    """Return the model holder of the transcription engine of the application."""
    return _transcription_engine(request).model_holder


def get_native_tools_probe(request: Request) -> NativeToolsProbe:
    """Return the native tool check of the document engine of the application."""
    return _document_engine(request).probe


def get_transcription_queue(request: Request) -> WorkQueue:
    """Return the work queue of the transcription engine of the application."""
    return _transcription_engine(request).queue


def get_document_queue(request: Request) -> WorkQueue:
    """Return the work queue of the document engine of the application."""
    return _document_engine(request).queue


def get_transcription_uploads(request: Request) -> WorkQueue:
    """Return the queue that bounds transcription requests in flight."""
    return _transcription_engine(request).uploads


def get_document_uploads(request: Request) -> WorkQueue:
    """Return the queue that bounds document requests in flight."""
    return _document_engine(request).uploads
