# Copyright (c) 2026 Nikolai Zelensky

"""Tests for transcription model."""

import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType

import pytest

import audiodoc.transcription_engine.model as model_module
from audiodoc.transcription_engine.config import ModelConfig
from tests.support.transcription_engine.transcription_config import transcription_config


@pytest.fixture(name="factory_options")
def fixture_factory_options(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    """Replace faster-whisper with a factory that records its arguments."""
    captured: dict[str, object] = {}

    def fake_whisper_model(model_path: object, **kwargs: object) -> object:
        captured["model_path"] = model_path
        captured.update(kwargs)
        return object()

    fake_module = ModuleType("faster_whisper")
    fake_module.WhisperModel = fake_whisper_model
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_module)
    return captured


def test_whisper_model_factory_uses_configurable_device_and_offline_options(
    factory_options: dict[str, object], tmp_path: Path
) -> None:
    model = ModelConfig(
        size="small",
        path="/opt/models/whisper-small",
        device="cuda",
        compute_type="float16",
        cpu_threads=6,
        offline=True,
    )
    config = replace(transcription_config(tmp_path), model=model)

    model_module.ModelHolder(config).load()

    expected_options = {
        "model_path": "/opt/models/whisper-small",
        "device": "cuda",
        "compute_type": "float16",
        "cpu_threads": 6,
        "num_workers": 1,
        "local_files_only": True,
        "revision": None,
    }
    assert factory_options == expected_options, "the model factory ignored the config"


def test_whisper_model_factory_pins_revision_of_named_model(
    factory_options: dict[str, object], tmp_path: Path
) -> None:
    config = transcription_config(tmp_path)
    named = replace(config, model=replace(config.model, size="base.en"))

    model_module.ModelHolder(named).load()

    expected_revision = "3d3d5dee26484f91867d81cb899cfcf72b96be6c"
    assert factory_options.get("revision") == expected_revision, (
        "the named model was not loaded at its pinned revision"
    )


def test_whisper_model_factory_builds_one_worker_per_concurrent_transcription(
    factory_options: dict[str, object], tmp_path: Path
) -> None:
    config = transcription_config(tmp_path)
    concurrent = replace(config, limits=replace(config.limits, max_concurrent=3))

    model_module.ModelHolder(concurrent).load()

    expected_workers = 3
    assert factory_options.get("num_workers") == expected_workers, (
        "the model did not get a worker for each concurrent transcription"
    )
