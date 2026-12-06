# Copyright (c) 2026 Nikolai Zelensky
"""Diagnostics of the native document-processing tools and their installation."""

import logging
import shutil
from collections.abc import Sequence
from dataclasses import dataclass

from audiodoc.core.diagnostics import FAIL_STATUS, DiagnosticCheck
from audiodoc.document_engine.extractors.djvu.tools import DjvuTools, find_djvu_tools
from audiodoc.document_engine.ocr.tesseract import (
    _get_pytesseract,
    list_languages,
)

logger = logging.getLogger(__name__)

REQUIRED_TESSERACT_LANGUAGES = ("rus", "eng")
TESSERACT_CHECK_NAME = "Tesseract"
DJVULIBRE_CHECK_NAME = "DjVuLibre"


@dataclass(frozen=True, slots=True)
class NativeToolsStatus:
    """Describe the availability of native document-processing tools."""

    tesseract: str | None
    languages: tuple[str, ...]
    djvu_tools: DjvuTools

    @property
    def djvulibre(self) -> bool:
        """Return whether all required DjVuLibre executables are available."""
        return all((self.djvu_tools.djvused, self.djvu_tools.ddjvu))


def check_native_tools() -> NativeToolsStatus:
    """Inspect Tesseract and DjVuLibre without failing on missing tools."""
    tesseract = shutil.which("tesseract")
    languages: tuple[str, ...] = ()

    if tesseract is not None:
        try:
            pytesseract = _get_pytesseract()
        except ImportError:
            logger.warning("Unable to query Tesseract language data")
        else:
            try:
                languages = tuple(sorted(set(list_languages())))
            except (OSError, pytesseract.TesseractError):
                logger.warning("Unable to query Tesseract language data")

    return NativeToolsStatus(
        tesseract=tesseract,
        languages=languages,
        djvu_tools=find_djvu_tools(),
    )


def native_checks(status: NativeToolsStatus) -> tuple[DiagnosticCheck, ...]:
    """Convert the native tool status into the Tesseract and DjVuLibre checks."""
    return (_tesseract_check(status), _djvulibre_check(status))


def _tesseract_check(status: NativeToolsStatus) -> DiagnosticCheck:
    """Check the Tesseract executable and its required language data."""
    if status.tesseract is None:
        return DiagnosticCheck(
            TESSERACT_CHECK_NAME,
            "FAIL",
            "The Tesseract executable was not found.",
        )
    missing_languages = [
        language
        for language in REQUIRED_TESSERACT_LANGUAGES
        if language not in status.languages
    ]
    if missing_languages:
        return DiagnosticCheck(
            TESSERACT_CHECK_NAME,
            "FAIL",
            "Missing language data: " + ", ".join(missing_languages) + ".",
        )
    return DiagnosticCheck(
        TESSERACT_CHECK_NAME,
        "OK",
        f"Executable found at {status.tesseract}; rus and eng languages are available.",
    )


def _djvulibre_check(status: NativeToolsStatus) -> DiagnosticCheck:
    """Check that the required DjVuLibre executables are available."""
    missing_djvu_tools = [
        name
        for name, path in (
            ("djvused", status.djvu_tools.djvused),
            ("ddjvu", status.djvu_tools.ddjvu),
        )
        if path is None
    ]
    if missing_djvu_tools:
        return DiagnosticCheck(
            DJVULIBRE_CHECK_NAME,
            "FAIL",
            "Missing executables: " + ", ".join(missing_djvu_tools) + ".",
        )
    return DiagnosticCheck(
        DJVULIBRE_CHECK_NAME,
        "OK",
        "All required DjVuLibre executables are available.",
    )


def native_install_commands(
    checks: Sequence[DiagnosticCheck],
) -> tuple[tuple[str, str], ...]:
    """Return OS-specific installation commands for missing native tools."""
    failed_names = {check.name for check in checks if check.status == FAIL_STATUS}
    packages: dict[str, list[str]] = {
        "apt": [],
        "dnf": [],
        "pacman": [],
    }

    if TESSERACT_CHECK_NAME in failed_names:
        packages["apt"].extend(
            ("tesseract-ocr", "tesseract-ocr-rus", "tesseract-ocr-eng")
        )
        packages["dnf"].extend(
            ("tesseract", "tesseract-langpack-rus", "tesseract-langpack-eng")
        )
        packages["pacman"].extend(
            ("tesseract", "tesseract-data-rus", "tesseract-data-eng")
        )

    if DJVULIBRE_CHECK_NAME in failed_names:
        packages["apt"].append("djvulibre-bin")
        packages["dnf"].append("djvulibre")
        packages["pacman"].append("djvulibre")

    if not any(packages.values()):
        return ()

    return (
        ("Debian/Ubuntu", f"sudo apt install {' '.join(packages['apt'])}"),
        ("Fedora/RHEL", f"sudo dnf install {' '.join(packages['dnf'])}"),
        ("Arch Linux", f"sudo pacman -S {' '.join(packages['pacman'])}"),
    )
