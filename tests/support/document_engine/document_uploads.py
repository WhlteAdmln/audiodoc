# Copyright (c) 2026 Nikolai Zelensky
"""Track multipart uploads of the Document Engine and post documents to it."""

from pathlib import Path
from typing import IO

import aiohttp
import pytest
import starlette.formparsers


def track_upload_files(
    monkeypatch: pytest.MonkeyPatch,
    directory: Path,
) -> list[IO[bytes]]:
    """Track multipart temporary files and force them to disk."""
    original = starlette.formparsers.SpooledTemporaryFile
    opened: list[IO[bytes]] = []

    def tracked(*args: object, **kwargs: object) -> IO[bytes]:
        kwargs["max_size"] = 1
        kwargs["dir"] = directory
        # pylint: disable-next=consider-using-with  # the caller owns the handle
        handle = original(*args, **kwargs)
        opened.append(handle)
        return handle

    monkeypatch.setattr(starlette.formparsers, "SpooledTemporaryFile", tracked)
    return opened


async def post_document(
    url: str,
    data: bytes,
    filename: str,
) -> tuple[int, dict[str, object]]:
    """Post a document to the endpoint and return the status and the JSON body."""
    form = aiohttp.FormData()
    form.add_field(
        "file",
        data,
        filename=filename,
        content_type="application/octet-stream",
    )
    async with (
        aiohttp.ClientSession() as session,
        session.post(
            f"{url}/process-document",
            data=form,
        ) as response,
    ):
        payload = await response.json()
        return response.status, payload


def upload_state(
    opened: list[IO[bytes]],
    directory: Path,
) -> dict[str, object]:
    """Describe whether the uploads were spooled, closed and removed."""
    return {
        "spooled": bool(opened),
        "closed": all(handle.closed for handle in opened),
        "left_files": sorted(path.name for path in directory.iterdir()),
    }


def clean_rejection(detail: str) -> tuple[int, dict[str, str], dict[str, object]]:
    """Return the outcome of a rejected upload that left nothing behind."""
    clean_upload = {"spooled": True, "closed": True, "left_files": []}
    return 400, {"detail": detail, "code": "document_rejected"}, clean_upload
