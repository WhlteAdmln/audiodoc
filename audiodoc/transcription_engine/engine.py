# Copyright (c) 2026 Nikolai Zelensky
"""Transcription engine that owns its model, storage and queues."""

import asyncio
from pathlib import Path

from audiodoc.core.errors import ServerBusyError
from audiodoc.core.work_queue import WorkQueue
from audiodoc.transcription_engine.config import TranscriptionConfig
from audiodoc.transcription_engine.model import ModelHolder
from audiodoc.transcription_engine.temp_files import (
    cleanup_stale_files,
    ensure_temp_dir,
)


class TranscriptionEngine:
    """Own the Whisper model, the private audio storage and the transcription queues.

    The work queue bounds the transcriptions that run or wait; the upload queue
    admits no more requests, uploads included, than the work queue holds. Startup
    prepares the storage, loads the model in a worker thread and opens the work
    queue; shutdown waits until the admitted work has finished.
    """

    def __init__(self, config: TranscriptionConfig) -> None:
        """Build the model holder and the queues from the engine config."""
        limits = config.limits
        self.config = config
        self.model_holder = ModelHolder(config)
        self.queue = WorkQueue(
            limits.max_concurrent,
            limits.max_waiting,
            error_factory=ServerBusyError,
        )
        self.uploads = WorkQueue(
            limits.max_concurrent + limits.max_waiting,
            0,
            error_factory=ServerBusyError,
        )

    async def startup(self) -> None:
        """Prepare the audio storage, load the model and open the work queue."""
        ensure_temp_dir(self.config)
        cleanup_stale_files(self.config)
        await asyncio.to_thread(self.model_holder.load)
        self.queue.start()

    async def shutdown(self) -> None:
        """Reject new work and wait until the admitted work has finished."""
        await self.queue.shutdown()

    def health(self) -> dict[str, object]:
        """Return the configured model name and whether the model is loaded."""
        model = self.config.model
        return {
            "model": Path(model.path).name if model.path else model.size,
            "loaded": self.model_holder.is_loaded,
        }

    def readiness(self) -> dict[str, object]:
        """Return whether the model is loaded."""
        return {"model_loaded": self.model_holder.is_loaded}
