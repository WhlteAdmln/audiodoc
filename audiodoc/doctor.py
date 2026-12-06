# Copyright (c) 2026 Nikolai Zelensky
"""Installation diagnostics of the system and of both engines."""

import os
from collections.abc import Mapping

from audiodoc.config import ConfigError, load_settings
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
    """Collect system, native dependency, model, and CUDA diagnostics."""
    source = os.environ if environ is None else environ
    checks = [
        *collect_system_checks(source),
        *native_checks(check_native_tools()),
    ]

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
        model = configured_settings.transcription().model
        if offline:
            checks.append(check_whisper_model(model, offline=True))
        else:
            checks.append(check_whisper_model(model))
        checks.append(check_cuda_device(model))

    return tuple(checks)
