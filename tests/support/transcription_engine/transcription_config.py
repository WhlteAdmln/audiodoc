# Copyright (c) 2026 Nikolai Zelensky
"""Transcription engine configs for tests."""

from pathlib import Path

from audiodoc.transcription_engine.config import (
    ModelConfig,
    TranscriptionConfig,
    TranscriptionLimits,
)


def transcription_config(temp_dir: Path) -> TranscriptionConfig:
    """Return the config of the default settings with the given audio directory."""
    return TranscriptionConfig(
        model=ModelConfig(
            size="small",
            path="",
            device="cpu",
            compute_type="int8",
            cpu_threads=6,
            offline=False,
        ),
        limits=TranscriptionLimits(
            max_size=25 * 1024 * 1024,
            max_duration=600,
            timeout=180,
            max_concurrent=1,
            max_waiting=4,
        ),
        language="ru",
        beam_size=5,
        temp_dir=temp_dir,
        key="",
    )
