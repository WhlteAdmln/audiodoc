# Copyright (c) 2026 Nikolai Zelensky
"""Asynchronous, bounded execution of the synchronous Document Engine pipeline."""

import asyncio
import multiprocessing
from functools import partial

from audiodoc.common.deadline import Deadline
from audiodoc.common.isolated_call import (
    IsolatedMemoryError,
    IsolatedTimeoutError,
    run_isolated,
)
from audiodoc.common.work_queue import WorkQueue, await_worker, run_in_slot
from audiodoc.document_engine.limits import (
    DOCUMENT_PROCESSING_TIMEOUT,
    MAX_DOCUMENT_MEMORY,
)
from audiodoc.document_engine.pipeline import process_document_sync
from audiodoc.document_engine.result import DocumentResult
from audiodoc.errors.documents import PayloadTooLargeError, ProcessingTimeoutError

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
    *,
    queue: WorkQueue,
    _slot_acquired: bool = False,
) -> DocumentResult:
    """Process a document in a child process with bounded admission and deadline.

    The child process has a memory cap and is killed when the deadline expires,
    so a parser that never returns cannot keep the slot.

    ``_slot_acquired`` is reserved for the HTTP layer, which acquires admission
    before reading the multipart upload. Direct callers use the queue here.
    ``queue`` is owned by the application or direct caller.
    """
    return await run_in_slot(
        queue,
        partial(_run_pipeline, data, filename, max_characters),
        slot_acquired=_slot_acquired,
    )
