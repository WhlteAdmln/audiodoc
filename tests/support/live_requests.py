# Copyright (c) 2026 Nikolai Zelensky
"""Client requests that drive a live test server over real sockets."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import aiohttp

from tests.support.transcription_engine.builders import create_wav
from tests.support.upload_client import upload_file

if TYPE_CHECKING:
    import threading
    from collections.abc import AsyncIterator
    from pathlib import Path

    from tests.support.server import LiveServer


async def _upload_without_authorization(url: str, file_path: Path) -> int:
    with file_path.open("rb") as file_handle:
        form = aiohttp.FormData()
        form.add_field("file", file_handle, filename=file_path.name)
        async with (
            aiohttp.ClientSession() as session,
            session.post(url, data=form) as response,
        ):
            await response.read()
            return response.status


def upload_path(tmp_path: Path, endpoint: str) -> Path:
    """Write a small file that the endpoint accepts and return its path."""
    if endpoint.endswith("document"):
        document_path = tmp_path / "note.txt"
        document_path.write_text("Socket authentication test.", encoding="utf-8")
        return document_path
    audio_path = tmp_path / "voice.wav"
    audio_path.write_bytes(create_wav())
    return audio_path


def pick_key(live_server: LiveServer, choice: str) -> str | None:
    """Return the key described by ``choice``, or ``None`` for a missing key."""
    keys = {
        "audio key": live_server.whisper_api_key,
        "document key": live_server.document_api_key,
        "audio key without last character": live_server.whisper_api_key[:-1],
        "document key with suffix": f"{live_server.document_api_key}-extra",
        "audio key in upper case": live_server.whisper_api_key.upper(),
    }
    return keys.get(choice)


async def live_upload_status(url: str, file_path: Path, key: str | None) -> int:
    """Upload a file with the key, or without authorization, and return the status."""
    if key is None:
        return await _upload_without_authorization(url, file_path)
    status, _ = await upload_file(url, file_path, key)
    return status


async def get_live(
    url: str, headers: dict[str, str] | None = None
) -> tuple[int, dict[str, str], dict[str, object]]:
    """Send a GET request and return the status, lowercased headers and JSON body."""
    async with (
        aiohttp.ClientSession() as session,
        session.get(url, headers=headers) as response,
    ):
        is_json = response.content_type.endswith("json")
        body = await response.json() if is_json else {}
        lowered = {name.lower(): value for name, value in response.headers.items()}
        return response.status, lowered, body


@asynccontextmanager
async def _live_connection(
    live_server: LiveServer,
) -> AsyncIterator[tuple[asyncio.StreamReader, asyncio.StreamWriter]]:
    parsed_url = urlsplit(live_server.base_url)
    reader, writer = await asyncio.open_connection(parsed_url.hostname, parsed_url.port)
    try:
        yield reader, writer
    finally:
        writer.close()
        await writer.wait_closed()


async def send_raw_request(live_server: LiveServer, request: bytes) -> bytes:
    """Send raw HTTP bytes and return everything the server answers."""
    async with _live_connection(live_server) as (reader, writer):
        writer.write(request)
        await writer.drain()
        return await asyncio.wait_for(reader.read(), timeout=5)


async def send_partial_upload(
    live_server: LiveServer,
    request: bytes,
    body: bytes,
    rolled: threading.Event,
) -> bool:
    """Send a chunked upload without its end and wait until the body rolls to disk."""
    async with _live_connection(live_server) as (_reader, writer):
        writer.write(request)
        writer.write(f"{len(body):X}\r\n".encode("ascii"))
        writer.write(body)
        writer.write(b"\r\n")
        await writer.drain()
        return await asyncio.to_thread(rolled.wait, 5)
