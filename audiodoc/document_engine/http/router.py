# Copyright (c) 2026 Nikolai Zelensky
"""Document text extraction endpoint."""

import logging
from pathlib import Path
from typing import Annotated

from fastapi import Depends, File, Form, UploadFile

from audiodoc.core.errors import BackendError
from audiodoc.core.http.admission import admitted_router
from audiodoc.core.http.limited_upload import read_upload_limited
from audiodoc.core.http.schemas import ErrorResponse
from audiodoc.core.work_queue import WorkQueue
from audiodoc.document_engine.http.dependencies import (
    get_engine,
    get_queue,
    get_uploads,
)
from audiodoc.document_engine.http.schemas import DocumentResponse
from audiodoc.document_engine.limits import (
    MAX_DOCUMENT_SIZE,
    MAX_EXTRACTED_TEXT_LENGTH,
)
from audiodoc.document_engine.result import DocumentResult
from audiodoc.document_engine.runner import process_document
from audiodoc.document_engine.safe_log import log_safe

logger = logging.getLogger(__name__)

PROCESSING_FAILED_DETAIL = "Document processing failed"

router = admitted_router(lambda request: get_engine(request).config.key, get_uploads)


async def _process_upload(
    file: UploadFile,
    filename: str,
    max_characters: int | None,
    queue: WorkQueue,
) -> DocumentResult:
    """Read the upload inside a queue slot and run Document Engine on it."""
    # The work slot is taken before the spooled upload is read into memory.
    async with queue.slot():
        data = await read_upload_limited(file, MAX_DOCUMENT_SIZE)
        logger.info(
            "Document received: filename=%s, size=%s",
            log_safe(filename),
            len(data),
        )

        result = await process_document(
            data,
            filename,
            max_characters,
        )
        logger.info(
            "Document processed: filename=%s, format=%s, characters=%s",
            log_safe(filename),
            result["format"],
            result["characters"],
        )
        return result


@router.post(
    "/process-document",
    response_model=DocumentResponse,
    responses={
        400: {
            "model": ErrorResponse,
            "description": (
                "The document was rejected or uses an unsupported format "
                "(document_rejected, unsupported_format)."
            ),
        },
        401: {
            "model": ErrorResponse,
            "description": "Missing or invalid document key (unauthorized).",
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
                "The document payload exceeds the processing limit (payload_too_large)."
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
                "The engine is disabled on this server (engine_disabled), a "
                "required dependency is missing (dependency_missing), or the "
                "work queue is full (server_busy)."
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
            "description": "Document processing timed out (processing_timeout).",
        },
    },
)
async def process_document_endpoint(
    file: Annotated[UploadFile, File(json_schema_extra={"format": "binary"})],
    queue: Annotated[WorkQueue, Depends(get_queue)],
    max_characters: Annotated[
        int | None, Form(ge=1, le=MAX_EXTRACTED_TEXT_LENGTH)
    ] = None,
) -> DocumentResult:
    """Extract text from a document through Document Engine."""
    filename = Path(file.filename or "document").name

    try:
        return await _process_upload(file, filename, max_characters, queue)

    except BackendError as error:
        logger.warning(
            "Document rejected: filename=%s, status=%s",
            log_safe(filename),
            error.status_code,
        )
        raise
    except Exception as error:
        logger.exception(
            "Document processing failed: filename=%s",
            log_safe(filename),
        )
        raise BackendError(PROCESSING_FAILED_DETAIL) from error
    finally:
        await file.close()
