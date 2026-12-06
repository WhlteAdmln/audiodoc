# Copyright (c) 2026 Nikolai Zelensky
"""Uvicorn-backed live server fixture for API support tests."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

from audiodoc.api.middleware import BodySizeLimitMiddleware
from audiodoc.config import Settings, get_settings
from audiodoc.main import create_app
from audiodoc.transcription_engine import model as model_module
from tests.support.core.server import serving

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from fastapi import FastAPI

    from audiodoc.transcription_engine.config import TranscriptionConfig


@dataclass(frozen=True, slots=True)
class LiveServer:
    """Connection details and isolated resources for a live test server."""

    base_url: str
    whisper_api_key: str
    document_api_key: str
    temp_dir: Path


@dataclass(frozen=True, slots=True)
class LiveServerOptions:
    """Optional settings for an isolated live test server."""

    whisper_api_key: str = "test-whisper-key"
    document_api_key: str = "test-document-key"
    allow_unauthenticated: bool = False
    enable_docs: bool = False
    max_body_size: int | None = None


@dataclass(frozen=True, slots=True)
class _FakeSegment:
    text: str = "Test transcription"


@dataclass(frozen=True, slots=True)
class _FakeInfo:
    duration: float = 1.0
    language: str = "ru"


class _FakeWhisperModel:
    """Provide deterministic transcription without loading a real model."""

    @staticmethod
    def transcribe(
        audio: str,
        *,
        language: str | None,
        beam_size: int,
        vad_filter: bool,
    ) -> tuple[Iterator[_FakeSegment], _FakeInfo]:
        """Return one fixed segment whatever the audio and options are."""
        _ = (audio, language, beam_size, vad_filter)
        return iter((_FakeSegment(),)), _FakeInfo()


def _live_server_settings(options: LiveServerOptions, temp_dir: Path) -> Settings:
    """Return isolated application settings for a live test."""
    return replace(
        get_settings(),
        AUDIODOC_AUDIO_KEY=options.whisper_api_key,
        AUDIODOC_DOCUMENT_KEY=options.document_api_key,
        ALLOW_UNAUTHENTICATED=options.allow_unauthenticated,
        ENABLE_DOCS=options.enable_docs,
        TEMP_DIR=str(temp_dir),
    )


def _use_fake_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace the Whisper model factory with a fast fake."""

    def build_fake_model(_config: TranscriptionConfig) -> _FakeWhisperModel:
        return _FakeWhisperModel()

    monkeypatch.setattr(model_module, "_build_model", build_fake_model)


def _create_live_application(
    options: LiveServerOptions, configured_settings: Settings
) -> FastAPI:
    """Create the application with optional test-specific body limits."""
    application = create_app(configured_settings)
    if options.max_body_size is not None:
        middleware = next(
            (
                item
                for item in application.user_middleware
                if item.cls is BodySizeLimitMiddleware
            ),
            None,
        )
        if middleware is None:
            raise AssertionError
        middleware.kwargs["max_body_size"] = options.max_body_size
    return application


@pytest.fixture(name="live_server")
def fixture_live_server(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    request: pytest.FixtureRequest,
) -> Iterator[LiveServer]:
    """Run the real FastAPI application on an isolated loopback port."""
    options = getattr(request, "param", LiveServerOptions())
    if not isinstance(options, LiveServerOptions):
        raise TypeError

    _use_fake_model(monkeypatch)
    configured_settings = _live_server_settings(options, tmp_path)
    with serving(_create_live_application(options, configured_settings)) as base_url:
        yield LiveServer(
            base_url=base_url,
            whisper_api_key=options.whisper_api_key,
            document_api_key=options.document_api_key,
            temp_dir=tmp_path,
        )
