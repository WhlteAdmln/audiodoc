# Copyright (c) 2026 Nikolai Zelensky
"""Fake native tool checks and statuses for document engine tests."""

import threading
from types import SimpleNamespace

from audiodoc.document_engine.diagnostics import NativeToolsStatus
from audiodoc.document_engine.extractors.djvu.tools import DjvuTools

RELEASE_WAIT_SECONDS = 30.0


class FakeNativeToolsCheck:
    """Stand in for ``check_native_tools`` and record each run."""

    def __init__(self, languages: tuple[str, ...], *, held: bool = False) -> None:
        """Report the languages; a held check waits until ``release`` is set."""
        self.status = NativeToolsStatus(
            "/opt/fake/tesseract",
            languages,
            DjvuTools("/opt/fake/djvused", "/opt/fake/ddjvu"),
        )
        self.release = threading.Event()
        if not held:
            self.release.set()
        self.calls = 0
        self.thread_names: list[str] = []

    def __call__(self) -> NativeToolsStatus:
        """Count the run, wait for the release and return the status."""
        self.calls += 1
        self.thread_names.append(threading.current_thread().name)
        self.release.wait(RELEASE_WAIT_SECONDS)
        return self.status


def no_native_tools() -> SimpleNamespace:
    """Report that no OCR or DjVu tools are installed."""
    return SimpleNamespace(tesseract=None, languages=(), djvulibre=False)
