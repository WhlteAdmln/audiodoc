# Copyright (c) 2026 Nikolai Zelensky
"""Typed application errors with safe client-facing messages."""

from audiodoc.errors.documents import (
    DependencyMissingError,
    DocumentRejectedError,
    ProcessingTimeoutError,
    UnsupportedFormatError,
)
from audiodoc.errors.transcription import (
    AudioTooLongError,
    InvalidAudioError,
    ModelNotReadyError,
    TranscriptionTimeoutError,
)

__all__ = [
    "AudioTooLongError",
    "DependencyMissingError",
    "DocumentRejectedError",
    "InvalidAudioError",
    "ModelNotReadyError",
    "ProcessingTimeoutError",
    "TranscriptionTimeoutError",
    "UnsupportedFormatError",
]
