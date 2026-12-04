# Copyright (c) 2026 Nikolai Zelensky
"""Bounded reads and writes for uploaded files."""

import asyncio
import contextlib
from pathlib import Path

from fastapi import UploadFile

from audiodoc.errors.documents import PayloadTooLargeError
from audiodoc.errors.messages import ERROR_MESSAGES, SIZE_UNITS

KIBIBYTE = 1024
MEBIBYTE = KIBIBYTE * KIBIBYTE
CHUNK_SIZE = MEBIBYTE


def _size(limit: int) -> str:
    """Render a byte limit exactly in the largest unit that divides it."""
    if limit % MEBIBYTE == 0:
        return SIZE_UNITS["mebibytes"].format(size=limit // MEBIBYTE)
    if limit % KIBIBYTE == 0:
        return SIZE_UNITS["kibibytes"].format(size=limit // KIBIBYTE)
    return SIZE_UNITS["bytes"].format(size=limit)


def _too_large(limit: int) -> PayloadTooLargeError:
    return PayloadTooLargeError(
        ERROR_MESSAGES["upload_too_large"].format(limit=_size(limit))
    )


async def read_upload_limited(file: UploadFile, limit: int) -> bytes:
    """Read an upload in chunks and never retain more than ``limit`` bytes."""
    data = bytearray()
    while chunk := await file.read(CHUNK_SIZE):
        if len(data) + len(chunk) > limit:
            raise _too_large(limit)
        data.extend(chunk)
    return bytes(data)


async def save_upload_limited(file: UploadFile, destination: Path, limit: int) -> int:
    """Save an upload in chunks and never write more than ``limit`` bytes.

    The destination is opened, written and closed in a worker thread, so disk
    access never blocks the event loop.
    """
    total = 0
    async with contextlib.AsyncExitStack() as stack:
        output = await asyncio.to_thread(destination.open, "wb")
        stack.push_async_callback(asyncio.to_thread, output.close)
        while chunk := await file.read(CHUNK_SIZE):
            if total + len(chunk) > limit:
                raise _too_large(limit)
            await asyncio.to_thread(output.write, chunk)
            total += len(chunk)
    return total
