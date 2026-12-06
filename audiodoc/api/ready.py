# Copyright (c) 2026 Nikolai Zelensky
"""Readiness diagnostics for native OCR and DJVU dependencies."""

from typing import Annotated

from fastapi import APIRouter, Depends

from audiodoc.core.http.schemas import ErrorResponse
from audiodoc.document_engine.engine import DocumentEngine
from audiodoc.document_engine.http.dependencies import (
    find_engine as find_document_engine,
)
from audiodoc.transcription_engine.engine import TranscriptionEngine
from audiodoc.transcription_engine.http.dependencies import (
    find_engine as find_transcription_engine,
)

router = APIRouter()


@router.get(
    "/ready",
    responses={
        503: {
            "model": ErrorResponse,
            "description": (
                "The native tool check did not finish in time (diagnostics_timeout)."
            ),
            "headers": {
                "Retry-After": {
                    "description": "Seconds to wait before retrying.",
                    "schema": {"type": "string"},
                }
            },
        },
    },
)
async def ready(
    transcription: Annotated[
        TranscriptionEngine | None, Depends(find_transcription_engine)
    ],
    document: Annotated[DocumentEngine | None, Depends(find_document_engine)],
) -> dict[str, object]:
    """Report whether optional document-processing dependencies are installed.

    The native tool check runs at most once at a time, its result is reused
    for 30 seconds, and a request waits for it at most 10 seconds.

    Returns:
        Boolean Tesseract/DjVuLibre status, available Tesseract languages, and
        the current Whisper model state; the fields of a disabled engine are
        left out and its checks skipped. This endpoint requires no API key.

    """
    return {
        **(await document.readiness() if document is not None else {}),
        **(transcription.readiness() if transcription is not None else {}),
    }
