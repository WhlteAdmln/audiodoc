# Copyright (c) 2026 Nikolai Zelensky
"""Unauthenticated liveness endpoint that reports Whisper model state."""

from typing import Annotated

from fastapi import APIRouter, Depends

from audiodoc.transcription_engine.engine import TranscriptionEngine
from audiodoc.transcription_engine.http.dependencies import get_engine

router = APIRouter()


@router.get("/health")
async def health(
    transcription: Annotated[TranscriptionEngine, Depends(get_engine)],
) -> dict[str, object]:
    """Return service liveness, configured model name, and load state.

    Returns:
        A JSON-compatible status object. This endpoint requires no API key.

    """
    return {"status": "ok", **transcription.health()}
