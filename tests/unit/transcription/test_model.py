# Copyright (c) 2026 Nikolai Zelensky

"""Tests for transcription model."""

import sys
from types import ModuleType

import pytest

import audiodoc.transcription.model as model_module
from audiodoc.config import Settings


def test_whisper_model_factory_uses_configurable_device_and_offline_options(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = {}

    def fake_whisper_model(model_path: object, **kwargs: object) -> object:
        captured["model_path"] = model_path
        captured.update(kwargs)
        return object()

    fake_module = ModuleType("faster_whisper")
    fake_module.WhisperModel = fake_whisper_model
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_module)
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
        "local_files_only": True,
    }
    assert captured == expected_options, "the model factory ignored the settings"
