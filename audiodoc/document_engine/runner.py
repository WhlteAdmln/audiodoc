# Copyright (c) 2026 Nikolai Zelensky
"""Asynchronous, bounded execution of the synchronous Document Engine pipeline."""

import asyncio
import multiprocessing

from audiodoc.core.deadline import Deadline
from audiodoc.core.errors import PayloadTooLargeError
from audiodoc.core.work_queue import await_worker
from audiodoc.document_engine.errors.documents import ProcessingTimeoutError
from audiodoc.document_engine.isolated_call import (
    IsolatedMemoryError,
    IsolatedTimeoutError,
    run_isolated,
)
from audiodoc.document_engine.limits import (
    DOCUMENT_PROCESSING_TIMEOUT,
    MAX_DOCUMENT_MEMORY,
)
from audiodoc.document_engine.pipeline import process_document_sync
from audiodoc.document_engine.result import DocumentResult

# The fork server imports the pipeline once; each document forks a fresh child.
_CONTEXT = multiprocessing.get_context("forkserver")
_CONTEXT.set_forkserver_preload([process_document_sync.__module__])


def _extract_in_child(
    data: bytes,
    filename: str,
    max_characters: int | None,
    deadline: Deadline,
) -> DocumentResult:
    """Run the pipeline in a child process that is killed at the deadline."""
    try:
        return run_isolated(
            _CONTEXT,
            process_document_sync,
            (data, filename, max_characters, deadline),
            timeout=deadline.remaining(),
            memory_limit=MAX_DOCUMENT_MEMORY,
        )
    except IsolatedTimeoutError as error:
        raise ProcessingTimeoutError from error
    except IsolatedMemoryError as error:
        raise PayloadTooLargeError from error


async def _run_pipeline(
    data: bytes,
    filename: str,
    max_characters: int | None,
) -> DocumentResult:
    """Run one pipeline in a child process and hold the slot until it exits."""
    deadline = Deadline(DOCUMENT_PROCESSING_TIMEOUT)
    worker = asyncio.create_task(
        asyncio.to_thread(
            _extract_in_child,
            data,
            filename,
            max_characters,
            deadline,
        )
    )
    return await await_worker(worker)


async def process_document(
    data: bytes,
    filename: str,
    max_characters: int | None = None,
) -> DocumentResult:
    """Process a document in a child process with a deadline.

    The caller holds the work slot of the document queue for the whole call.
    The child process has a memory cap and is killed when the deadline expires,
    so a parser that never returns cannot keep the slot.
    """
    return await _run_pipeline(data, filename, max_characters)
