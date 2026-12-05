# Copyright (c) 2026 Nikolai Zelensky
"""Readiness check error that stays here until the document engine owns it."""

from typing import ClassVar

from audiodoc.core.errors import AppError
from audiodoc.errors.messages import ERROR_MESSAGES


class DiagnosticsTimeoutError(AppError):
    """The native tool check did not finish in time (HTTP 503 with a retry hint)."""

    code: ClassVar[str] = "diagnostics_timeout"
    status_code = 503
    public_message = ERROR_MESSAGES["diagnostics_timeout"]
    headers: ClassVar[dict[str, str]] = {"Retry-After": "30"}
