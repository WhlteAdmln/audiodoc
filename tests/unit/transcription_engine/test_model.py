# Copyright (c) 2026 Nikolai Zelensky

"""Tests for transcription model."""

import sys
from types import ModuleType

import pytest

import audiodoc.transcription_engine.model as model_module
from audiodoc.config import Settings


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
    factory_options: dict[str, object],
) -> None:
    configured_settings = Settings(
        WHISPER_MODEL_SIZE="small",
        WHISPER_MODEL_PATH="/opt/models/whisper-small",
        WHISPER_DEVICE="cuda",
        WHISPER_COMPUTE_TYPE="float16",
        WHISPER_CPU_THREADS=6,
        WHISPER_OFFLINE=True,
    )

    model_module.ModelHolder(configured_settings).load()

    expected_options = {
        "model_path": "/opt/models/whisper-small",
        "device": "cuda",
        "compute_type": "float16",
        "cpu_threads": 6,
        "num_workers": 1,
        "local_files_only": True,
        "revision": None,
    }
    assert factory_options == expected_options, "the model factory ignored the settings"


def test_whisper_model_factory_pins_revision_of_named_model(
    factory_options: dict[str, object],
) -> None:
    model_module.ModelHolder(Settings(WHISPER_MODEL_SIZE="base.en")).load()

    expected_revision = "3d3d5dee26484f91867d81cb899cfcf72b96be6c"
    assert factory_options.get("revision") == expected_revision, (
        "the named model was not loaded at its pinned revision"
    )


def test_whisper_model_factory_builds_one_worker_per_concurrent_transcription(
    factory_options: dict[str, object],
) -> None:
    model_module.ModelHolder(Settings(MAX_CONCURRENT_TRANSCRIPTIONS=3)).load()

    expected_workers = 3
    assert factory_options.get("num_workers") == expected_workers, (
        "the model did not get a worker for each concurrent transcription"
    )
