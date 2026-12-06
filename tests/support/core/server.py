# Copyright (c) 2026 Nikolai Zelensky
"""Uvicorn runner that serves an application on an isolated loopback port."""

from __future__ import annotations

import socket
import threading
import time
from contextlib import contextmanager
from typing import TYPE_CHECKING

import uvicorn

if TYPE_CHECKING:
    from collections.abc import Iterator

    from starlette.types import ASGIApp

_SERVER_EXITED_BEFORE_START = "Uvicorn stopped before startup completed"
_SERVER_START_TIMEOUT = "Uvicorn test server did not start"
_SERVER_SHUTDOWN_TIMEOUT = "Uvicorn test server did not stop"


def _wait_until_started(server: uvicorn.Server, thread: threading.Thread) -> None:
    """Wait for the server startup, failing when it stops or takes too long."""
    deadline = time.monotonic() + 10
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError(_SERVER_EXITED_BEFORE_START)
        if time.monotonic() >= deadline:
            raise TimeoutError(_SERVER_START_TIMEOUT)
        thread.join(timeout=0.01)


@contextmanager
def _stopping(server: uvicorn.Server, thread: threading.Thread) -> Iterator[None]:
    """Ask the server to exit and join its thread when the block ends."""
    try:
        yield
    finally:
        server.should_exit = True
        if thread.ident is not None:
            thread.join(timeout=10)
        if thread.is_alive():
            raise RuntimeError(_SERVER_SHUTDOWN_TIMEOUT)


@contextmanager
def serving(app: ASGIApp) -> Iterator[str]:
    """Run the application with its lifespan in a thread and yield its base URL."""
    host = "127.0.0.1"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((host, 0))
        listener.listen()
        listener.settimeout(0)
        port = listener.getsockname()[1]
        config = uvicorn.Config(
            app=app,
            host=host,
            port=port,
            lifespan="on",
            log_level="warning",
            access_log=False,
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(
            target=server.run,
            kwargs={"sockets": [listener]},
            name="audiodoc-test-uvicorn",
            daemon=True,
        )
        with _stopping(server, thread):
            thread.start()
            _wait_until_started(server, thread)
            yield f"http://{host}:{port}"
