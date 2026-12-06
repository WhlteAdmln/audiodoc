# Copyright (c) 2026 Nikolai Zelensky
"""Installation diagnostics of the Whisper model and the CUDA device."""

import importlib
from collections.abc import Callable
from pathlib import Path

from audiodoc.core.diagnostics import DiagnosticCheck
from audiodoc.transcription_engine.config import ModelConfig
from audiodoc.transcription_engine.model_revisions import (
    MODEL_REVISIONS,
    InstalledModel,
    read_revision_marker,
)

CUDA_DEVICE = "cuda"
WHISPER_MODEL_CHECK_NAME = "Whisper model"


def _model_files_present(directory: Path) -> bool:
    """Return whether a directory contains the essential Whisper model files."""
    return (
        directory.is_dir()
        and (directory / "config.json").is_file()
        and (directory / "model.bin").is_file()
    )


def _describe_model(installed: InstalledModel | None) -> str:
    """Describe the name and revision of a model, or its unknown revision."""
    if installed is None:
        return "unknown revision"
    return f"model {installed.name!r}, revision {installed.revision}"


def _pinned_model(model_name: str) -> InstalledModel | None:
    """Return a model at its pinned revision, or None when it has no pin."""
    revision = MODEL_REVISIONS.get(model_name)
    return None if revision is None else InstalledModel(model_name, revision)


def _check_configured_model(model_directory: Path) -> DiagnosticCheck:
    """Check a model stored at an explicitly configured path."""
    if _model_files_present(model_directory):
        return DiagnosticCheck(
            WHISPER_MODEL_CHECK_NAME,
            "OK",
            f"Model files are present: {model_directory} "
            f"({_describe_model(read_revision_marker(model_directory))}).",
        )
    return DiagnosticCheck(
        WHISPER_MODEL_CHECK_NAME,
        "FAIL",
        f"Configured model directory is missing or incomplete: {model_directory}.",
    )


def _check_model_cache(model_name: str, *, offline: bool) -> DiagnosticCheck:
    """Check whether a named model is cached or can be downloaded."""
    try:
        download_model = importlib.import_module("faster_whisper.utils").download_model
    except ImportError:
        return DiagnosticCheck(
            WHISPER_MODEL_CHECK_NAME,
            "FAIL",
            "faster-whisper is not installed.",
        )

    try:
        cached_path = _cached_model_path(download_model, model_name)
    except ValueError:
        return DiagnosticCheck(
            WHISPER_MODEL_CHECK_NAME,
            "FAIL",
            f"Unsupported Whisper model name: {model_name}.",
        )
    return _check_cached_model(model_name, cached_path, offline=offline)


def _cached_model_path(
    download_model: Callable[..., str], model_name: str
) -> Path | None:
    """Return the locally cached model directory, or None when it is not cached."""
    try:
        return Path(
            download_model(
                model_name,
                local_files_only=True,
                revision=MODEL_REVISIONS.get(model_name),
            )
        )
    except OSError:
        return None


def _check_cached_model(
    model_name: str, cached_path: Path | None, *, offline: bool
) -> DiagnosticCheck:
    """Check a cached model or whether it can still be downloaded."""
    if cached_path is not None and _model_files_present(cached_path):
        return DiagnosticCheck(
            WHISPER_MODEL_CHECK_NAME,
            "OK",
            f"Model {model_name!r} is available in the local cache "
            f"({_describe_model(_pinned_model(model_name))}).",
        )

    if offline:
        return DiagnosticCheck(
            WHISPER_MODEL_CHECK_NAME,
            "FAIL",
            f"Model {model_name!r} is not available or is incomplete "
            "in the local cache while offline mode is enabled by "
            "WHISPER_OFFLINE or audiodoc doctor --offline.",
        )

    return DiagnosticCheck(
        WHISPER_MODEL_CHECK_NAME,
        "OK",
        f"Model {model_name!r} is not cached locally; it can be "
        "downloaded on first startup.",
    )


def check_whisper_model(
    model: ModelConfig, *, offline: bool = False
) -> DiagnosticCheck:
    """Check whether the configured Whisper model is present or downloadable."""
    if model.path:
        return _check_configured_model(Path(model.path))

    return _check_model_cache(model.size, offline=offline or model.offline)


def _cuda_device_count() -> int:
    """Return the number of CUDA devices visible to CTranslate2."""
    ctranslate2 = importlib.import_module("ctranslate2")
    return int(ctranslate2.get_cuda_device_count())


def check_cuda_device(model: ModelConfig) -> DiagnosticCheck:
    """Check CUDA visibility when the configured Whisper device requires it."""
    if model.device != CUDA_DEVICE:
        return DiagnosticCheck(
            "CUDA",
            "OK",
            f"CUDA is not required for WHISPER_DEVICE={model.device!r}.",
        )
    return _check_visible_cuda_devices()


def _check_visible_cuda_devices() -> DiagnosticCheck:
    """Check that CTranslate2 can see at least one CUDA device."""
    try:
        device_count = _cuda_device_count()
    except (
        AttributeError,
        ImportError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
    ) as error:
        return DiagnosticCheck(
            "CUDA",
            "FAIL",
            f"Unable to inspect CUDA devices: {type(error).__name__}.",
        )

    if device_count < 1:
        return DiagnosticCheck(
            "CUDA",
            "FAIL",
            "WHISPER_DEVICE=cuda but no CUDA devices are visible to CTranslate2.",
        )

    return DiagnosticCheck(
        "CUDA",
        "OK",
        f"CTranslate2 can see {device_count} CUDA device(s).",
    )
