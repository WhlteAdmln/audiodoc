# Copyright (c) 2026 Nikolai Zelensky
"""Whisper transcription endpoint."""

import logging
from typing import Annotated

from fastapi import Depends, File, UploadFile

from audiodoc.api.dependencies import (
    get_app_settings,
    get_model_holder,
    get_transcription_queue,
    get_transcription_uploads,
)
from audiodoc.api.schemas import TranscribeResponse
from audiodoc.config import Settings
from audiodoc.core.errors import BackendError
from audiodoc.core.http.admission import admitted_router
from audiodoc.core.http.limited_upload import save_upload_limited
from audiodoc.core.http.schemas import ErrorResponse
from audiodoc.core.work_queue import WorkQueue
from audiodoc.transcription_engine.config import TranscriptionConfig
from audiodoc.transcription_engine.errors import ModelNotReadyError
from audiodoc.transcription_engine.model import ModelHolder
from audiodoc.transcription_engine.service import TranscriptionResult, transcribe_file
from audiodoc.transcription_engine.temp_files import temp_audio_file

logger = logging.getLogger(__name__)

MODEL_NOT_LOADED_DETAIL = "Whisper model is not loaded"
TRANSCRIPTION_FAILED_DETAIL = "Transcription failed"

router = admitted_router(
    lambda request: get_app_settings(request).transcription().key,
    get_transcription_uploads,
)


async def _transcribe_upload(
    file: UploadFile,
    queue: WorkQueue,
    configured_model_holder: ModelHolder,
    config: TranscriptionConfig,
) -> TranscriptionResult:
    """Copy the upload to private storage inside a queue slot and transcribe it."""
    # The work slot is taken before the spooled upload is copied to private storage.
    async with queue.slot():
        with temp_audio_file(file.filename or "audio", config) as file_path:
            await save_upload_limited(file, file_path, config.limits.max_size)
            return await transcribe_file(
                file_path,
                configured_model_holder=configured_model_holder,
                config=config,
            )


@router.post(
    "/transcribe",
    response_model=TranscribeResponse,
    description=(
        "Save an audio upload and return its Whisper transcription.\n\n"
        "Args:\n"
        "    file: Multipart audio file from the client.\n\n"
        "Returns:\n"
        "    The recognized text, detected language, and audio duration.\n\n"
        "Raises:\n"
        "    AppError: For missing model, invalid duration, oversized audio, or\n"
        "        an internal transcription failure."
    ),
    responses={
        400: {
            "model": ErrorResponse,
            "description": (
                "Audio is unreadable (invalid_audio) or exceeds the duration "
                "limit (audio_too_long)."
            ),
        },
        401: {
            "model": ErrorResponse,
            "description": "Missing or invalid audio key (unauthorized).",
            "headers": {
                "WWW-Authenticate": {
                    "description": "Bearer authentication challenge.",
                    "schema": {"type": "string"},
                }
            },
        },
        413: {
            "model": ErrorResponse,
            "description": (
                "The audio upload exceeds MAX_AUDIO_SIZE (payload_too_large)."
            ),
        },
        422: {
            "model": ErrorResponse,
            "description": (
                "The multipart form is missing a field or has an invalid value "
                "(invalid_request)."
            ),
        },
        500: {
            "model": ErrorResponse,
            "description": "Unexpected internal failure (internal_error).",
        },
        503: {
            "model": ErrorResponse,
            "description": (
                "The model is not ready (model_not_ready), or the work queue "
                "is full (server_busy)."
            ),
            "headers": {
                "Retry-After": {
                    "description": "Seconds to wait before retrying.",
                    "schema": {"type": "string"},
                }
            },
        },
        504: {
            "model": ErrorResponse,
            "description": "Transcription timed out (transcription_timeout).",
        },
    },
)
async def transcribe(
    file: Annotated[UploadFile, File(json_schema_extra={"format": "binary"})],
    configured_model_holder: Annotated[ModelHolder, Depends(get_model_holder)],
    queue: Annotated[WorkQueue, Depends(get_transcription_queue)],
    configured_settings: Annotated[Settings, Depends(get_app_settings)],
) -> TranscriptionResult:
    """Save an audio upload and return its Whisper transcription.

    Args:
        file: Multipart audio file from the client.
        configured_model_holder: Application-owned Whisper model holder.
        queue: Application-owned transcription work queue.
        configured_settings: Settings the application was created with.

    Returns:
        The recognized text, detected language, and audio duration.

    Raises:
        AppError: For missing model, invalid duration, oversized audio, or an
            internal transcription failure; backend errors from queueing or
            transcription are re-raised unchanged.

    """
    if not configured_model_holder.is_loaded:
        raise ModelNotReadyError(MODEL_NOT_LOADED_DETAIL)

    try:
        return await _transcribe_upload(
            file, queue, configured_model_holder, configured_settings.transcription()
        )

    except BackendError:
        raise
    except Exception:
        logger.exception("Audio transcription failed")
        raise BackendError(TRANSCRIPTION_FAILED_DETAIL) from None
    finally:
        await file.close()
