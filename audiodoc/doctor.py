# Copyright (c) 2026 Nikolai Zelensky
"""Installation diagnostics for Whisper, CUDA, and native tools."""

import importlib
import os
from collections.abc import Callable, Mapping
from pathlib import Path

from audiodoc.config import ConfigError, Settings, load_settings
from audiodoc.core.diagnostics import DiagnosticCheck
from audiodoc.document_engine.diagnostics import check_native_tools
from audiodoc.system_diagnostics import collect_system_checks
from audiodoc.transcription_engine.model_revisions import (
    MODEL_REVISIONS,
    InstalledModel,
    read_revision_marker,
)

REQUIRED_TESSERACT_LANGUAGES = ("rus", "eng")
CUDA_DEVICE = "cuda"
TESSERACT_CHECK_NAME = "Tesseract"
DJVULIBRE_CHECK_NAME = "DjVuLibre"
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
    configured_settings: Settings, *, offline: bool = False
) -> DiagnosticCheck:
    """Check whether the configured Whisper model is present or downloadable."""
    configured_path = configured_settings.WHISPER_MODEL_PATH
    if configured_path:
        return _check_configured_model(Path(configured_path))

    return _check_model_cache(
        configured_settings.WHISPER_MODEL_SIZE,
        offline=offline or configured_settings.WHISPER_OFFLINE,
    )


def _cuda_device_count() -> int:
    """Return the number of CUDA devices visible to CTranslate2."""
    ctranslate2 = importlib.import_module("ctranslate2")
    return int(ctranslate2.get_cuda_device_count())


def check_cuda_device(configured_settings: Settings) -> DiagnosticCheck:
    """Check CUDA visibility when the configured Whisper device requires it."""
    if configured_settings.WHISPER_DEVICE != CUDA_DEVICE:
        return DiagnosticCheck(
            "CUDA",
            "OK",
            f"CUDA is not required for WHISPER_DEVICE="
            f"{configured_settings.WHISPER_DEVICE!r}.",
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


def _collect_native_checks() -> tuple[DiagnosticCheck, ...]:
    """Convert shared native-tool information into diagnostic results."""
    native_tools = check_native_tools()
    checks: list[DiagnosticCheck] = []

    if native_tools.tesseract is None:
        checks.append(
            DiagnosticCheck(
                TESSERACT_CHECK_NAME,
                "FAIL",
                "The Tesseract executable was not found.",
            )
        )
    else:
        missing_languages = [
            language
            for language in REQUIRED_TESSERACT_LANGUAGES
            if language not in native_tools.languages
        ]
        if missing_languages:
            checks.append(
                DiagnosticCheck(
                    TESSERACT_CHECK_NAME,
                    "FAIL",
                    "Missing language data: " + ", ".join(missing_languages) + ".",
                )
            )
        else:
            checks.append(
                DiagnosticCheck(
                    TESSERACT_CHECK_NAME,
                    "OK",
                    f"Executable found at {native_tools.tesseract}; "
                    "rus and eng languages are available.",
                )
            )

    missing_djvu_tools = [
        name
        for name, path in (
            ("djvused", native_tools.djvu_tools.djvused),
            ("ddjvu", native_tools.djvu_tools.ddjvu),
        )
        if path is None
    ]

    if missing_djvu_tools:
        checks.append(
            DiagnosticCheck(
                DJVULIBRE_CHECK_NAME,
                "FAIL",
                "Missing executables: " + ", ".join(missing_djvu_tools) + ".",
            )
        )
    else:
        checks.append(
            DiagnosticCheck(
                DJVULIBRE_CHECK_NAME,
                "OK",
                "All required DjVuLibre executables are available.",
            )
        )

    return tuple(checks)


def collect_doctor_checks(
    environ: Mapping[str, str] | None = None,
    *,
    offline: bool = False,
) -> tuple[DiagnosticCheck, ...]:
    """Collect system, native dependency, model, and CUDA diagnostics."""
    source = os.environ if environ is None else environ
    checks = [*collect_system_checks(source), *_collect_native_checks()]

    try:
        configured_settings = load_settings(source)
    except ConfigError as error:
        problems = "; ".join(problem.partition(" Got:")[0] for problem in error.errors)
        checks.append(
            DiagnosticCheck(
                "Whisper configuration",
                "FAIL",
                f"Invalid application settings: {problems}.",
            )
        )
    else:
        if offline:
            checks.append(check_whisper_model(configured_settings, offline=True))
        else:
            checks.append(check_whisper_model(configured_settings))
        checks.append(check_cuda_device(configured_settings))

    return tuple(checks)
