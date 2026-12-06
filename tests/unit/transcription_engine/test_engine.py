# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the transcription engine."""

import asyncio
import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from audiodoc.transcription_engine import model as model_module
from audiodoc.transcription_engine.engine import TranscriptionEngine
from tests.support.core.work_queues import QueueCapacity, measure_capacity
from tests.support.transcription_engine.transcription_config import transcription_config
from tests.support.transcription_engine.whisper import silent_model


def test_sizes_the_work_queue_from_the_limits(tmp_path: Path) -> None:
    config = transcription_config(tmp_path)
    engine = TranscriptionEngine(
        replace(config, limits=replace(config.limits, max_concurrent=3, max_waiting=2))
    )
    actual = measure_capacity(engine.queue)
    expected = QueueCapacity(active=3, waiting=2)
    assert actual == expected, "the work queue ignored the limits"


def test_bounds_the_uploads_by_the_work_queue_size(tmp_path: Path) -> None:
    config = transcription_config(tmp_path)
    engine = TranscriptionEngine(
        replace(config, limits=replace(config.limits, max_concurrent=2, max_waiting=5))
    )
    actual = measure_capacity(engine.uploads)
    expected = QueueCapacity(active=7, waiting=0)
    assert actual == expected, "the uploads are not bounded by the work queue"


def test_loads_the_model_on_startup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(model_module, "_build_model", lambda _config: silent_model())
    engine = TranscriptionEngine(transcription_config(tmp_path / "модель"))
    asyncio.run(engine.startup())
    assert engine.model_holder.is_loaded is True, "startup did not load the model"


def test_creates_a_private_temp_dir_on_startup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(model_module, "_build_model", lambda _config: silent_model())
    directory = tmp_path / "audio spool 7"
    asyncio.run(TranscriptionEngine(transcription_config(directory)).startup())
    actual = stat.S_IMODE(directory.stat().st_mode)
    expected = 0o700
    assert actual == expected, "startup did not create a private temp dir"


def test_removes_stale_audio_files_on_startup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(model_module, "_build_model", lambda _config: silent_model())
    stale = tmp_path / "3f9c0a1b2d4e5f60718293a4b5c6d7e8.ogg"
    stale.write_bytes(b"old upload")
    os.utime(stale, (1_600_000_000, 1_600_000_000))
    asyncio.run(TranscriptionEngine(transcription_config(tmp_path)).startup())
    assert stale.exists() is False, "startup kept a stale audio file"


def test_rejects_work_after_shutdown(tmp_path: Path) -> None:
    engine = TranscriptionEngine(transcription_config(tmp_path))
    asyncio.run(engine.shutdown())
    actual = measure_capacity(engine.queue)
    expected = QueueCapacity(active=0, waiting=0)
    assert actual == expected, "a stopped engine admitted work"


def test_admits_work_again_after_a_new_startup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(model_module, "_build_model", lambda _config: silent_model())
    engine = TranscriptionEngine(transcription_config(tmp_path))
    asyncio.run(engine.shutdown())
    asyncio.run(engine.startup())
    actual = measure_capacity(engine.queue)
    expected = QueueCapacity(active=1, waiting=4)
    assert actual == expected, "a restarted engine rejected work"


def test_names_the_model_folder_in_health(tmp_path: Path) -> None:
    config = transcription_config(tmp_path)
    folder = "/srv/модели/whisper-large-v3-q5"
    engine = TranscriptionEngine(
        replace(config, model=replace(config.model, path=folder))
    )
    expected = {"model": "whisper-large-v3-q5", "loaded": False}
    assert engine.health() == expected, "health did not name the model folder"


def test_names_the_model_size_in_health_without_a_model_path(tmp_path: Path) -> None:
    config = transcription_config(tmp_path)
    engine = TranscriptionEngine(
        replace(config, model=replace(config.model, size="distil-medium.en"))
    )
    expected = {"model": "distil-medium.en", "loaded": False}
    assert engine.health() == expected, "health did not name the model size"


def test_reports_the_loaded_model_in_readiness(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(model_module, "_build_model", lambda _config: silent_model())
    engine = TranscriptionEngine(transcription_config(tmp_path / "ready spool"))
    asyncio.run(engine.startup())
    expected = {"model_loaded": True}
    assert engine.readiness() == expected, "readiness missed the loaded model"
