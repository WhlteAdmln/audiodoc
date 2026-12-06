# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the health endpoint."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from audiodoc.api import health as health_module
from audiodoc.config import Settings
from audiodoc.transcription_engine.engine import TranscriptionEngine


def test_reports_the_model_of_the_transcription_engine() -> None:
    settings = Settings(WHISPER_MODEL_PATH="/srv/models/whisper-medium-q8")
    app = FastAPI()
    app.state.transcription_engine = TranscriptionEngine(settings.transcription())
    app.include_router(health_module.router)

    response = TestClient(app).get("/health")

    expected = {"status": "ok", "model": "whisper-medium-q8", "loaded": False}
    assert response.json() == expected, "health ignored the engine model"


def test_reports_only_the_status_when_transcription_is_disabled() -> None:
    app = FastAPI()
    app.state.transcription_engine = None
    app.include_router(health_module.router)

    response = TestClient(app).get("/health")

    expected = {"status": "ok"}
    assert response.json() == expected, "health reported a disabled model"
