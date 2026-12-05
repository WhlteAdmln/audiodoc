# Copyright (c) 2026 Nikolai Zelensky
"""Typed configuration of the transcription engine."""

import importlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

AUTO_LANGUAGE = "auto"


@dataclass(frozen=True, slots=True)
class ModelConfig:
    """Which Whisper model the engine loads and on which hardware it runs."""

    size: str
    path: str
    device: str
    compute_type: str
    cpu_threads: int
    offline: bool


@dataclass(frozen=True, slots=True)
class TranscriptionLimits:
    """Bounds on one audio upload and on the transcriptions in flight."""

    max_size: int
    max_duration: int
    timeout: int
    max_concurrent: int
    max_waiting: int


@dataclass(frozen=True, slots=True)
class TranscriptionConfig:
    """Everything the transcription engine takes from the application settings."""

    model: ModelConfig
    limits: TranscriptionLimits
    language: str
    beam_size: int
    temp_dir: Path
    key: str


@lru_cache(maxsize=1)
def whisper_language_codes() -> frozenset[str]:
    """Return the language codes that faster-whisper accepts."""
    tokenizer = importlib.import_module("faster_whisper.tokenizer")
    # pylint: disable-next=protected-access  # faster-whisper has no public list
    return frozenset(tokenizer._LANGUAGE_CODES)  # noqa: SLF001  # no public list
