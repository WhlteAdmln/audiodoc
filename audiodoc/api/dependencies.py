# Copyright (c) 2026 Nikolai Zelensky
"""Shared FastAPI dependencies for application resources."""

from typing import cast

from fastapi import Request

from audiodoc.api.native_tools import NativeToolsProbe
from audiodoc.config import Settings
from audiodoc.core.work_queue import WorkQueue
from audiodoc.transcription_engine.model import ModelHolder


def get_app_settings(request: Request) -> Settings:
    """Return the settings the request application was created with."""
    return cast("Settings", request.app.state.settings)


def get_model_holder(request: Request) -> ModelHolder:
    """Return the model holder owned by the request application."""
    return cast("ModelHolder", request.app.state.model_holder)


def get_native_tools_probe(request: Request) -> NativeToolsProbe:
    """Return the native tool check shared by the requests of the application."""
    return cast("NativeToolsProbe", request.app.state.native_tools_probe)


def get_transcription_queue(request: Request) -> WorkQueue:
    """Return the transcription queue owned by the request application."""
    return cast("WorkQueue", request.app.state.transcription_queue)


def get_document_queue(request: Request) -> WorkQueue:
    """Return the document queue owned by the request application."""
    return cast("WorkQueue", request.app.state.document_queue)


def get_transcription_uploads(request: Request) -> WorkQueue:
    """Return the queue that bounds transcription requests in flight."""
    return cast("WorkQueue", request.app.state.transcription_uploads)


def get_document_uploads(request: Request) -> WorkQueue:
    """Return the queue that bounds document requests in flight."""
    return cast("WorkQueue", request.app.state.document_uploads)
