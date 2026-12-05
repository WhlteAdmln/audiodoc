# Copyright (c) 2026 Nikolai Zelensky
"""Lifecycle holder for the process-wide Whisper model."""

import importlib
import logging
from collections.abc import Iterable
from typing import Protocol, cast

import numpy as np
from numpy.typing import NDArray

from audiodoc.transcription_engine.config import TranscriptionConfig
from audiodoc.transcription_engine.model_revisions import MODEL_REVISIONS

logger = logging.getLogger(__name__)


class _WhisperModelNotLoadedError(RuntimeError):
    """Raised when the Whisper model has not been initialized."""

    def __init__(self) -> None:
        """Initialize the model state error."""
        super().__init__("Whisper model is not loaded")


class _TranscriptionSegment(Protocol):
    """Expose the segment data consumed by the transcription service."""

    text: str


class _TranscriptionInfo(Protocol):
    """Expose the metadata consumed by the transcription service."""

    duration: float
    language: str | None


class _WhisperModel(Protocol):
    """Expose the Whisper model operation used by the application."""

    def transcribe(
        self,
        audio: NDArray[np.float32],
        *,
        language: str | None,
        beam_size: int,
        vad_filter: bool,
    ) -> tuple[Iterable[_TranscriptionSegment], _TranscriptionInfo]:
        """Return the generated segments and associated metadata."""
        ...


def _build_model(config: TranscriptionConfig) -> _WhisperModel:
    """Construct Whisper lazily from the transcription engine config."""
    whisper_model_factory = importlib.import_module("faster_whisper").WhisperModel
    model = config.model
    return cast(
        "_WhisperModel",
        whisper_model_factory(
            model.path or model.size,
            device=model.device,
            compute_type=model.compute_type,
            cpu_threads=model.cpu_threads,
            num_workers=config.limits.max_concurrent,
            local_files_only=model.offline,
            revision=None if model.path else MODEL_REVISIONS.get(model.size),
        ),
    )


class ModelHolder:
    """Owns the single Whisper model instance for this application process."""

    def __init__(self, config: TranscriptionConfig) -> None:
        """Initialize an empty model holder for the given config."""
        self._config = config
        self._model: _WhisperModel | None = None

    @property
    def is_loaded(self) -> bool:
        """Return whether the Whisper model has been initialized."""
        return self._model is not None

    def load(self) -> None:
        """Construct and store the configured Whisper model.

        Raises:
            ImportError: If the optional ``faster-whisper`` dependency is absent.
            RuntimeError: If model construction or model download fails.

        """
        logger.info(
            "Loading Whisper model: %s",
            self._config.model.path or self._config.model.size,
        )
        self._model = _build_model(self._config)
        logger.info("Whisper model loaded successfully")

    def get(self) -> _WhisperModel:
        """Return the loaded model or raise when startup has not completed.

        Returns:
            The initialized Whisper model instance.

        Raises:
            RuntimeError: If ``load()`` has not completed successfully.

        """
        if self._model is None:
            raise _WhisperModelNotLoadedError
        return self._model
