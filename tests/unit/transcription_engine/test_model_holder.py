# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the transcription model holder."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

import audiodoc.transcription_engine.model as model_module
from audiodoc.transcription_engine.config import TranscriptionConfig
from audiodoc.transcription_engine.model import ModelHolder
from tests.support.transcription_engine.transcription_config import transcription_config


def test_model_holder_reports_not_loaded_before_load(tmp_path: Path) -> None:
    holder = ModelHolder(transcription_config(tmp_path))
    assert holder.is_loaded is False, "a new holder must not report a loaded model"


def test_model_holder_raises_from_get_before_load(tmp_path: Path) -> None:
    holder = ModelHolder(transcription_config(tmp_path))
    with pytest.raises(RuntimeError, match="not loaded") as error:
        holder.get()
    expected_message = "Whisper model is not loaded"
    assert str(error.value) == expected_message, (
        "get must fail while no model is loaded"
    )


def test_model_holder_loads_once_from_factory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    created = SimpleNamespace(name="fake-whisper")
    calls = []

    def build_model(_config: TranscriptionConfig) -> object:
        calls.append(True)
        return created

    monkeypatch.setattr(model_module, "_build_model", build_model)
    holder = ModelHolder(transcription_config(tmp_path))

    holder.load()

    expected_state = (True, True, [True])
    assert (holder.is_loaded, holder.get() is created, calls) == expected_state, (
        "load must build the model once and expose it"
    )


def test_model_holder_passes_its_config_to_factory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = transcription_config(tmp_path / "large")
    configured = replace(config, model=replace(config.model, size="large"))
    created = SimpleNamespace(name="application-whisper")
    received: list[TranscriptionConfig] = []

    def build_model(given: TranscriptionConfig) -> SimpleNamespace:
        received.append(given)
        return created

    monkeypatch.setattr(model_module, "_build_model", build_model)
    holder = ModelHolder(configured)

    holder.load()

    expected_state = (True, [configured])
    assert (holder.get() is created, received) == expected_state, (
        "the factory must receive the holder config and its model be exposed"
    )
