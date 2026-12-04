# Copyright (c) 2026 Nikolai Zelensky
"""Locate external DjVuLibre tools."""

import shutil
from dataclasses import dataclass


@dataclass(frozen=True)
class DjvuTools:
    """Paths to DjVuLibre executables."""

    djvused: str | None
    ddjvu: str | None


def find_djvu_tools() -> DjvuTools:
    """Find djvused and ddjvu on PATH."""
    return DjvuTools(
        djvused=shutil.which("djvused"),
        ddjvu=shutil.which("ddjvu"),
    )
