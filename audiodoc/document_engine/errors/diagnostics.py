# Copyright (c) 2026 Nikolai Zelensky
"""Readiness check error of the document engine's native tools."""

from typing import ClassVar

from audiodoc.core.errors import AppError
from audiodoc.document_engine.messages import ERROR_MESSAGES


class DiagnosticsTimeoutError(AppError):
    """The native tool check did not finish in time (HTTP 503 with a retry hint)."""

    code: ClassVar[str] = "diagnostics_timeout"
    status_code = 503
    public_message = ERROR_MESSAGES["diagnostics_timeout"]
    headers: ClassVar[dict[str, str]] = {"Retry-After": "30"}
