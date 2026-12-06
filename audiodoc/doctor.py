# Copyright (c) 2026 Nikolai Zelensky
"""Installation diagnostics of the system and of the enabled engines."""

import os
from collections.abc import Mapping

from audiodoc.config import (
    DOCUMENT_ENGINE,
    ENGINE_NAMES,
    TRANSCRIPTION_ENGINE,
    ConfigError,
    Settings,
    key_names,
    load_engines,
    load_settings,
)
from audiodoc.core.diagnostics import DiagnosticCheck
from audiodoc.document_engine.diagnostics import check_native_tools, native_checks
from audiodoc.system_diagnostics import collect_system_checks
from audiodoc.transcription_engine.diagnostics import (
    check_cuda_device,
    check_whisper_model,
)


def collect_doctor_checks(
    environ: Mapping[str, str] | None = None,
    *,
    offline: bool = False,
) -> tuple[DiagnosticCheck, ...]:
    """Collect system, configuration and enabled engine diagnostics.

    An invalid engine list counts as every engine, so the checks still run and
    the configuration check reports the list.
    """
    source = os.environ if environ is None else environ
    engines = _enabled_engines(source)
    checks = [*collect_system_checks(source, key_names(engines))]
    if DOCUMENT_ENGINE in engines:
        checks.extend(native_checks(check_native_tools()))
    try:
        configured_settings = load_settings(source)
    except ConfigError as error:
        problems = "; ".join(problem.partition(" Got:")[0] for problem in error.errors)
        checks.append(
            DiagnosticCheck(
                "Configuration",
                "FAIL",
                f"Invalid application settings: {problems}.",
            )
        )
    else:
        if TRANSCRIPTION_ENGINE in engines:
            checks.extend(_whisper_checks(configured_settings, offline=offline))
    return tuple(checks)


def _enabled_engines(source: Mapping[str, str]) -> tuple[str, ...]:
    """Return the enabled engines, or every engine when the list is invalid."""
    try:
        return load_engines(source)
    except ConfigError:
        return ENGINE_NAMES


def _whisper_checks(
    configured_settings: Settings, *, offline: bool
) -> list[DiagnosticCheck]:
    """Return the Whisper model and CUDA checks of the configured model."""
    model = configured_settings.transcription().model
    return [
        check_whisper_model(model, offline=True)
        if offline
        else check_whisper_model(model),
        check_cuda_device(model),
    ]
