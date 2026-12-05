# Copyright (c) 2026 Nikolai Zelensky
"""Typed transcription errors with safe client-facing messages."""

from audiodoc.errors.transcription import (
    AudioTooLongError,
    InvalidAudioError,
    ModelNotReadyError,
    TranscriptionTimeoutError,
)

__all__ = [
    "AudioTooLongError",
    "InvalidAudioError",
    "ModelNotReadyError",
    "TranscriptionTimeoutError",
]
