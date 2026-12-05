# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the health endpoint."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from audiodoc.api import health as health_module
from audiodoc.config import Settings
from audiodoc.transcription_engine.engine import TranscriptionEngine
from tests.support.settings_cache import fixture_fresh_settings_cache

__all__ = ["fixture_fresh_settings_cache"]


@pytest.mark.usefixtures("fresh_settings_cache")
def test_reports_the_process_model_without_app_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WHISPER_MODEL_PATH", "/srv/models/whisper-medium-q8")
    app = FastAPI()
    app.state.transcription_engine = TranscriptionEngine(Settings().transcription())
    app.include_router(health_module.router)

    response = TestClient(app).get("/health")

    expected_model = "whisper-medium-q8"
    assert response.json()["model"] == expected_model, "process settings ignored"
