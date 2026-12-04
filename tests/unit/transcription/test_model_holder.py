# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the transcription model holder."""

from types import SimpleNamespace

import pytest

import audiodoc.transcription.model as model_module
from audiodoc.config import Settings
from audiodoc.transcription.model import ModelHolder


def test_model_holder_reports_not_loaded_before_load() -> None:
    holder = ModelHolder()
    assert holder.is_loaded is False, "a new holder must not report a loaded model"


def test_model_holder_raises_from_get_before_load() -> None:
    holder = ModelHolder()
    with pytest.raises(RuntimeError, match="not loaded") as error:
        holder.get()
    expected_message = "Whisper model is not loaded"
    assert str(error.value) == expected_message, (
        "get must fail while no model is loaded"
    )


def test_model_holder_loads_once_from_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    created = SimpleNamespace(name="fake-whisper")
    calls = []

    def build_model() -> object:
        calls.append(True)
        return created

    monkeypatch.setattr(model_module, "_build_model", build_model)
    holder = ModelHolder()

    holder.load()

    expected_state = (True, True, [True])
    assert (holder.is_loaded, holder.get() is created, calls) == expected_state, (
        "load must build the model once and expose it"
    )


def test_model_holder_passes_application_settings_to_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured_settings = Settings(
        WHISPER_MODEL_SIZE="large",
        WHISPER_DEVICE="cuda",
    )
    created = SimpleNamespace(name="application-whisper")
    received_settings: list[Settings] = []

    def build_model(settings: Settings) -> SimpleNamespace:
        received_settings.append(settings)
        return created

    monkeypatch.setattr(model_module, "_build_model", build_model)
    holder = ModelHolder(configured_settings)

    holder.load()

    expected_state = (True, [configured_settings])
    assert (holder.get() is created, received_settings) == expected_state, (
        "the factory must receive the holder settings and its model be exposed"
    )


def test_build_model_uses_supplied_application_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured_settings = Settings(
        WHISPER_MODEL_SIZE="small",
        WHISPER_MODEL_PATH="/models/custom",
        WHISPER_DEVICE="cuda",
        WHISPER_COMPUTE_TYPE="float16",
        WHISPER_CPU_THREADS=3,
        WHISPER_OFFLINE=True,
    )
    captured: dict[str, object] = {}

    def fake_whisper_model(model_path: str, **kwargs: object) -> SimpleNamespace:
        captured["model_path"] = model_path
        captured.update(kwargs)
        return SimpleNamespace(name="fake")

    fake_module = SimpleNamespace(WhisperModel=fake_whisper_model)
    monkeypatch.setattr(
        model_module.importlib,
        "import_module",
        lambda _name: fake_module,
    )

    model_module.ModelHolder(configured_settings).load()

    expected_arguments = {
        "model_path": "/models/custom",
        "device": "cuda",
        "compute_type": "float16",
        "cpu_threads": 3,
        "num_workers": 1,
        "local_files_only": True,
        "revision": None,
    }
    assert captured == expected_arguments, (
        "WhisperModel must receive the supplied settings"
    )
