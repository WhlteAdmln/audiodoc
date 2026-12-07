# Copyright (c) 2026 Nikolai Zelensky
"""Synchronous document validation and bounded extraction pipeline."""

import logging

from audiodoc.core.deadline import Deadline, DeadlineExceededError
from audiodoc.core.errors import BackendError, PayloadTooLargeError
from audiodoc.core.validation import is_integer
from audiodoc.document_engine.detection import detect_format
from audiodoc.document_engine.errors.documents import (
    DocumentRejectedError,
    ProcessingTimeoutError,
    UnsupportedFormatError,
)
from audiodoc.document_engine.extractors import REGISTRY
from audiodoc.document_engine.extractors.base import ExtractContext
from audiodoc.document_engine.guards.zip_archive import validate_zip_archive
from audiodoc.document_engine.limits import (
    DOCUMENT_PROCESSING_TIMEOUT,
    MAX_DOCUMENT_SIZE,
    MAX_EXTRACTED_TEXT_LENGTH,
)
from audiodoc.document_engine.messages import ERROR_MESSAGES
from audiodoc.document_engine.result import (
    DocumentResult,
    ExtractionOutcome,
    build_result,
)
from audiodoc.document_engine.text_budget import TextBudget

logger = logging.getLogger(__name__)

ZIP_FORMATS = {"docx", "xlsx", "pptx", "epub", "odt", "ods", "odp"}


class _InvalidTextLimitError(DocumentRejectedError):
    """Raised when the requested extraction text limit is invalid."""

    public_message = ERROR_MESSAGES["invalid_text_limit"]


class _EmptyDocumentError(DocumentRejectedError):
    """Raised when the uploaded document is empty."""

    public_message = ERROR_MESSAGES["empty_document"]


class _InvalidDocumentArchiveError(DocumentRejectedError):
    """Raised when a document contains an invalid archive."""

    public_message = ERROR_MESSAGES["invalid_document_archive"]


class _DocumentExtractionFailedError(DocumentRejectedError):
    """Raised when an extractor cannot read a document."""

    public_message = ERROR_MESSAGES["document_extraction_failed"]


def process_document_sync(
    data: bytes,
    filename: str,
    max_characters: int | None = None,
    deadline: Deadline | None = None,
) -> DocumentResult:
    """Validate a document, extract within a shared budget, and create its result.

    Args:
        data: Complete document bytes.
        filename: Client-supplied filename, used only for format detection.
        max_characters: Optional client hint; can only lower the server limit.
        deadline: Optional shared wall-clock deadline for this operation.

    Returns:
        A dictionary with ``format``, ``text``, ``characters``, and ``truncated``.

    Raises:
        UnsupportedFormatError: If the document format is not recognized.
        ProcessingTimeoutError: If the shared deadline expires.
        PayloadTooLargeError: If the document is too large or parsing it runs out
            of memory.
        BackendError: For other invalid or oversized documents.

    """
    limit = _get_text_limit(max_characters)
    operation_deadline = deadline or Deadline(DOCUMENT_PROCESSING_TIMEOUT)
    context = ExtractContext(
        budget=TextBudget(limit),
        deadline=operation_deadline,
        filename=filename,
    )

    try:
        return _run_extraction(data, filename, context)

    except DeadlineExceededError as error:
        raise ProcessingTimeoutError from error
    except MemoryError as error:
        raise PayloadTooLargeError from error


def _run_extraction(
    data: bytes, filename: str, context: ExtractContext
) -> DocumentResult:
    """Validate the input, extract its text and build the result."""
    _validate_document_input(data, context)
    filetype = detect_format(data, filename)
    if filetype is None:
        raise UnsupportedFormatError

    context.check()
    _validate_zip_document(data, filetype)
    context.check()

    text = _extract_document_text(data, filetype, context)
    context.check()
    outcome = ExtractionOutcome(
        format=filetype, text=text, stop_reason=context.budget.stop_reason
    )
    logger.info(
        "Document extracted: format=%s stop_reason=%s",
        outcome.format,
        outcome.stop_reason,
    )
    return build_result(outcome)


def _get_text_limit(max_characters: int | None) -> int:
    if max_characters is not None:
        if (
            not is_integer(max_characters)
            or not 1 <= max_characters <= MAX_EXTRACTED_TEXT_LENGTH
        ):
            raise _InvalidTextLimitError
        return min(MAX_EXTRACTED_TEXT_LENGTH, max_characters)
    return MAX_EXTRACTED_TEXT_LENGTH


def _validate_document_input(data: bytes, context: ExtractContext) -> None:
    context.check()
    if not data:
        raise _EmptyDocumentError
    if len(data) > MAX_DOCUMENT_SIZE:
        raise PayloadTooLargeError


def _validate_zip_document(data: bytes, filetype: str) -> None:
    if filetype in ZIP_FORMATS:
        try:
            validate_zip_archive(data)
        except ValueError as error:
            raise _InvalidDocumentArchiveError from error


def _extract_document_text(
    data: bytes,
    filetype: str,
    context: ExtractContext,
) -> str:
    extractor = REGISTRY.get(filetype)
    if extractor is None:
        raise UnsupportedFormatError

    try:
        return extractor(data, context=context)
    except (BackendError, DeadlineExceededError, MemoryError):
        raise
    except Exception as error:
        logger.exception("Document extractor failed: format=%s", filetype)
        raise _DocumentExtractionFailedError from error
