# Copyright (c) 2026 Nikolai Zelensky
"""Run the native tool check one at a time and reuse its result briefly."""

import asyncio
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

from audiodoc.document_engine.diagnostics import NativeToolsStatus, check_native_tools
from audiodoc.document_engine.errors.diagnostics import DiagnosticsTimeoutError

NATIVE_TOOLS_CACHE_SECONDS = 30.0
NATIVE_TOOLS_CHECK_TIMEOUT = 10.0


class NativeToolsProbe:
    """Share one native tool check between requests and cache its outcome.

    The check runs in a private single-thread executor, so it never takes a
    thread of the default pool that transcription and document work use. A
    new check starts only when no check runs and the last one started at least
    ``cache_seconds`` ago; every other request reuses the running or finished
    check.
    """

    def __init__(
        self,
        *,
        cache_seconds: float = NATIVE_TOOLS_CACHE_SECONDS,
        timeout: float = NATIVE_TOOLS_CHECK_TIMEOUT,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Configure the cache lifetime, the wait limit and the clock."""
        self._cache_seconds = cache_seconds
        self._timeout = timeout
        self._clock = clock
        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="audiodoc-native-tools"
        )
        self._lock = threading.Lock()
        self._check: Future[NativeToolsStatus] | None = None
        self._started_at = 0.0

    async def status(self) -> NativeToolsStatus:
        """Return the cached or a fresh native tool status.

        Raises:
            DiagnosticsTimeoutError: If the check does not finish within the
                timeout; the check keeps running and later requests reuse it.

        """
        check = self._current_check()
        try:
            return await asyncio.wait_for(
                asyncio.shield(asyncio.wrap_future(check)), self._timeout
            )
        except TimeoutError as error:
            raise DiagnosticsTimeoutError from error

    def _current_check(self) -> Future[NativeToolsStatus]:
        """Return the check to wait for, starting one when the cache expired."""
        with self._lock:
            now = self._clock()
            expired = now - self._started_at >= self._cache_seconds
            if self._check is None or (self._check.done() and expired):
                self._check = self._executor.submit(check_native_tools)
                self._started_at = now
            return self._check
