# Copyright (c) 2026 Nikolai Zelensky
"""Error response schema that every route publishes in ``contract/openapi.json``."""

from typing import Literal

from pydantic import BaseModel

ErrorCode = Literal[
    "internal_error",
    "server_busy",
    "engine_disabled",
    "document_rejected",
    "unsupported_format",
    "payload_too_large",
    "processing_timeout",
    "dependency_missing",
    "invalid_audio",
    "audio_too_long",
    "model_not_ready",
    "diagnostics_timeout",
    "transcription_timeout",
    "unauthorized",
    "invalid_request",
    "not_found",
    "method_not_allowed",
    "http_error",
]


class ErrorResponse(BaseModel):
    """Machine-readable HTTP error response."""

    detail: str
    code: ErrorCode
