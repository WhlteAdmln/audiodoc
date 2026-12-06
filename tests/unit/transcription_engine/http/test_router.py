# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the transcription engine router."""

from dataclasses import replace
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from typing import Never

import httpx2
import pytest
from fastapi.testclient import TestClient

from audiodoc.core import deadline as deadline_module
from audiodoc.transcription_engine.config import TranscriptionConfig
from audiodoc.transcription_engine.http.router import router
from tests.support.core.clock import FakeMonotonicClock
from tests.support.core.work_queues import closed_queue
from tests.support.transcription_engine.api_app import app_with_router
from tests.support.transcription_engine.builders import create_wav
from tests.support.transcription_engine.transcription_config import (
    transcription_config,
)
from tests.support.transcription_engine.whisper import (
    loaded_model_holder,
    overlong_model,
    speech_model,
)

UNREADABLE_AUDIO = "Не удалось прочитать аудиофайл"
TIMEOUT_DETAIL = "Превышено время обработки аудио"


class _UnexpectedAudioWriteError(AssertionError):
    """Raised when a test unexpectedly writes an audio file."""

    def __init__(self) -> None:
        """Initialize the test assertion error."""
        super().__init__("audio must not be copied when the queue is full")


@pytest.fixture(name="audio_dir")
def fixture_audio_dir(tmp_path: Path) -> Path:
    """Keep the temporary audio files of one test in its own directory."""
    directory = tmp_path / "audio"
    directory.mkdir()
    return directory


@pytest.fixture(name="audio_config")
def fixture_audio_config(audio_dir: Path) -> TranscriptionConfig:
    """Return an engine config that keeps temporary audio in the test directory."""
    return transcription_config(audio_dir)


def _limited(config: TranscriptionConfig, **limits: float) -> TranscriptionConfig:
    return replace(config, limits=replace(config.limits, **limits))


def _post(
    config: TranscriptionConfig,
    model: object,
    filename: str,
    data: bytes,
    content_type: str = "audio/wav",
) -> httpx2.Response:
    application = app_with_router(
        router, config=config, model_holder=loaded_model_holder(model)
    )
    return TestClient(application).post(
        "/transcribe", files={"file": (filename, data, content_type)}
    )


def _slow_model(clock: FakeMonotonicClock) -> SimpleNamespace:
    def transcribe(_audio: object, **_kwargs: object) -> object:
        clock.advance(0.2)
        return iter([]), SimpleNamespace(language="ru", duration=0.25)

    return SimpleNamespace(transcribe=transcribe)


@pytest.fixture(name="slow_response")
def fixture_slow_response(
    monkeypatch: pytest.MonkeyPatch, audio_dir: Path, audio_config: TranscriptionConfig
) -> httpx2.Response:
    """Post audio to a model that outlives the configured timeout."""
    clock = FakeMonotonicClock()
    monkeypatch.setattr(deadline_module, "time", clock)
    return _post(
        _limited(audio_config, timeout=0.1),
        _slow_model(clock),
        f"{audio_dir.name}-slow.wav",
        create_wav(),
    )


@pytest.fixture(name="busy_response")
def fixture_busy_response(monkeypatch: pytest.MonkeyPatch) -> httpx2.Response:
    """Post audio to a router whose queue is closed and fail if it is copied."""
    transcribe = import_module("audiodoc.transcription_engine.http.router")

    def unexpected_write(*_args: object, **_kwargs: object) -> Never:
        raise _UnexpectedAudioWriteError

    monkeypatch.setattr(transcribe, "save_upload_limited", unexpected_write)
    application = app_with_router(
        transcribe.router,
        model_holder=loaded_model_holder(speech_model()),
        queue=closed_queue(),
    )
    return TestClient(application).post(
        "/transcribe", files={"file": ("voice.ogg", b"audio", "audio/ogg")}
    )


def _leftovers(directory: Path) -> list[str]:
    return sorted(path.name for path in directory.iterdir())


def test_returns_text_language_and_duration(audio_config: TranscriptionConfig) -> None:
    response = _post(audio_config, speech_model(), "voice.wav", create_wav())

    expected_body = {"text": "recognized speech", "language": "ru", "duration": 1.5}
    assert response.json() == expected_body, "wrong transcription response"


@pytest.mark.parametrize(
    "filename",
    [
        "voice.wav",
        "../../../escape.wav",
        "/etc/cron.d/job.wav",
        "голос.wav",
        "name\x00.wav",
        "a.wav;rm -rf ~",
        "",
    ],
    ids=["plain", "dot-dot", "absolute", "cyrillic", "nul", "shell", "empty"],
)
def test_removes_the_temporary_file_after_success(
    audio_dir: Path, filename: str, audio_config: TranscriptionConfig
) -> None:
    _post(audio_config, speech_model(), filename, create_wav())

    expected_empty: list[str] = []
    assert _leftovers(audio_dir) == expected_empty, "audio stayed on disk"


@pytest.mark.parametrize(
    "filename",
    ["../escape.wav", "../../escape.wav", "/../escape.wav", "..\\escape.wav"],
)
def test_never_writes_outside_the_temporary_directory(
    tmp_path: Path, audio_dir: Path, filename: str, audio_config: TranscriptionConfig
) -> None:
    _post(audio_config, speech_model(), filename, create_wav())

    outside = sorted(path.name for path in tmp_path.iterdir() if path != audio_dir)

    expected_empty: list[str] = []
    assert outside == expected_empty, "an upload escaped its directory"


def test_rejects_audio_over_configured_duration(
    audio_config: TranscriptionConfig,
) -> None:
    response = _post(audio_config, overlong_model(), "long.wav", create_wav())

    expected_status = 400
    assert response.status_code == expected_status, "overlong audio was accepted"


def test_explains_the_duration_limit(audio_config: TranscriptionConfig) -> None:
    response = _post(audio_config, overlong_model(), "long.wav", create_wav())

    duration_message = "слишком длинное"
    assert duration_message in response.json()["detail"].lower(), "wrong detail"


def test_removes_the_temporary_file_after_overlong_audio(
    audio_dir: Path, audio_config: TranscriptionConfig
) -> None:
    _post(audio_config, overlong_model(), "long.wav", create_wav())

    expected_empty: list[str] = []
    assert _leftovers(audio_dir) == expected_empty, "overlong audio stayed on disk"


@pytest.mark.parametrize(
    ("filename", "data"),
    [
        ("corrupt.ogg", b"not an audio stream"),
        ("empty.wav", b""),
        ("fake.wav", b"RIFF\xff\xff\xff\xffWAVEfmt "),
        ("zip.ogg", b"PK\x03\x04" + b"\x00" * 64),
    ],
    ids=["text", "empty", "truncated-header", "zip"],
)
def test_rejects_unreadable_audio(
    filename: str, data: bytes, audio_config: TranscriptionConfig
) -> None:
    response = _post(audio_config, speech_model(), filename, data, "audio/ogg")

    expected_body = {"detail": UNREADABLE_AUDIO, "code": "invalid_audio"}
    assert response.json() == expected_body, "unreadable audio was not rejected"


def test_removes_the_temporary_file_after_unreadable_audio(
    audio_dir: Path, audio_config: TranscriptionConfig
) -> None:
    _post(
        audio_config,
        speech_model(),
        "corrupt.ogg",
        b"not an audio stream",
        "audio/ogg",
    )

    expected_empty: list[str] = []
    assert _leftovers(audio_dir) == expected_empty, "corrupt audio stayed on disk"


def test_rejects_audio_over_size_limit(
    audio_dir: Path, audio_config: TranscriptionConfig
) -> None:
    configured_config = _limited(audio_config, max_size=16)

    response = _post(
        configured_config, speech_model(), f"{audio_dir.name}.wav", create_wav()
    )

    expected_status = 413
    assert response.status_code == expected_status, "oversized audio was accepted"


def test_removes_the_partial_file_after_size_rejection(
    audio_dir: Path, audio_config: TranscriptionConfig
) -> None:
    configured_config = _limited(audio_config, max_size=16)
    _post(configured_config, speech_model(), "big.wav", create_wav())

    expected_empty: list[str] = []
    assert _leftovers(audio_dir) == expected_empty, "a partial upload stayed on disk"


def test_answers_gateway_timeout_for_slow_model(slow_response: httpx2.Response) -> None:
    expected_body = {"detail": TIMEOUT_DETAIL, "code": "transcription_timeout"}
    assert slow_response.json() == expected_body, "a slow model was not cut off"


@pytest.mark.usefixtures("slow_response")
def test_removes_the_temporary_file_after_timeout(audio_dir: Path) -> None:
    expected_empty: list[str] = []
    assert _leftovers(audio_dir) == expected_empty, "timed-out audio stayed on disk"


def test_answers_service_unavailable_without_loaded_model() -> None:
    response = TestClient(app_with_router(router)).post(
        "/transcribe", files={"file": ("voice.wav", create_wav(), "audio/wav")}
    )

    expected_status = 503
    assert response.status_code == expected_status, "an unloaded model answered"


def test_reports_model_not_ready_code_without_loaded_model() -> None:
    response = TestClient(app_with_router(router)).post(
        "/transcribe", files={"file": ("memo.ogg", b"OggS\x00\x02", "audio/ogg")}
    )

    expected_body = {"detail": "Whisper model is not loaded", "code": "model_not_ready"}
    assert response.json() == expected_body, "an unloaded model gave no code"


def test_reports_payload_too_large_code_for_oversized_audio(
    audio_dir: Path, audio_config: TranscriptionConfig
) -> None:
    configured_config = _limited(audio_config, max_size=23)

    response = _post(
        configured_config, speech_model(), f"{audio_dir.name}-big.wav", create_wav()
    )

    expected_code = "payload_too_large"
    assert response.json().get("code") == expected_code, "oversized audio gave no code"


def test_hides_unexpected_failure_behind_internal_error(
    monkeypatch: pytest.MonkeyPatch, audio_config: TranscriptionConfig
) -> None:
    transcribe = import_module("audiodoc.transcription_engine.http.router")

    def broken_transcription(*_args: object, **_kwargs: object) -> Never:
        raise RuntimeError

    monkeypatch.setattr(transcribe, "transcribe_file", broken_transcription)

    response = _post(audio_config, speech_model(), "lecture-07.wav", create_wav())

    expected_body = {"detail": "Transcription failed", "code": "internal_error"}
    assert response.json() == expected_body, "an unexpected failure gave no code"


def test_busy_queue_answers_service_unavailable(busy_response: httpx2.Response) -> None:
    expected_status = 503
    assert busy_response.status_code == expected_status, "a full queue copied audio"


def test_busy_queue_asks_client_to_retry_later(busy_response: httpx2.Response) -> None:
    expected_retry_after = "30"
    assert busy_response.headers.get("Retry-After") == expected_retry_after, (
        "no Retry-After on a busy queue"
    )


def test_publishes_the_audio_upload_as_binary() -> None:
    schema = app_with_router(router).openapi()["components"]["schemas"]
    body = schema["Body_transcribe_transcribe_post"]
    expected_format = "binary"
    assert body["properties"]["file"].get("format") == expected_format, (
        "the audio upload is not published as binary"
    )
