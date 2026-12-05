# Copyright (c) 2026 Nikolai Zelensky
"""Transcription response schema published in ``contract/openapi.json``."""

from pydantic import BaseModel


class TranscribeResponse(BaseModel):
    """Successful speech transcription response."""

    text: str
    language: str
    duration: float
