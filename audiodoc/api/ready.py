# Copyright (c) 2026 Nikolai Zelensky
"""Readiness diagnostics for native OCR and DJVU dependencies."""

from typing import Annotated

from fastapi import APIRouter, Depends

from audiodoc.api.dependencies import get_model_holder, get_native_tools_probe
from audiodoc.core.http.schemas import ErrorResponse
from audiodoc.document_engine.native_tools import NativeToolsProbe
from audiodoc.transcription_engine.model import ModelHolder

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
    configured_model_holder: Annotated[ModelHolder, Depends(get_model_holder)],
    native_tools_probe: Annotated[NativeToolsProbe, Depends(get_native_tools_probe)],
) -> dict[str, object]:
    """Report whether optional document-processing dependencies are installed.

    The native tool check runs at most once at a time, its result is reused
    for 30 seconds, and a request waits for it at most 10 seconds.

    Returns:
        Boolean Tesseract/DjVuLibre status, available Tesseract languages, and
        the current Whisper model state. This endpoint requires no API key.

    """
    native_tools = await native_tools_probe.status()
    return {
        "tesseract": native_tools.tesseract is not None,
        "languages": list(native_tools.languages),
        "djvulibre": native_tools.djvulibre,
        "model_loaded": configured_model_holder.is_loaded,
    }
