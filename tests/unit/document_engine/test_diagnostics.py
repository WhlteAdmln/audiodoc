# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the native tool diagnostics of the document engine."""

from audiodoc.core.diagnostics import DiagnosticCheck
from audiodoc.document_engine.diagnostics import (
    NativeToolsStatus,
    native_checks,
    native_install_commands,
)
from audiodoc.document_engine.extractors.djvu.tools import DjvuTools


def test_reports_available_native_tools() -> None:
    status = NativeToolsStatus(
        "/usr/local/bin/tesseract",
        ("eng", "osd", "rus"),
        DjvuTools("/usr/local/bin/djvused", "/usr/local/bin/ddjvu"),
    )

    actual = [(check.name, check.status) for check in native_checks(status)]
    expected = [("Tesseract", "OK"), ("DjVuLibre", "OK")]
    assert actual == expected, "available native tools were not reported as passing"


def test_reports_missing_tesseract_executable() -> None:
    status = NativeToolsStatus(
        None, (), DjvuTools("/usr/bin/djvused", "/usr/bin/ddjvu")
    )

    tesseract_check = native_checks(status)[0]

    expected = DiagnosticCheck(
        "Tesseract", "FAIL", "The Tesseract executable was not found."
    )
    assert tesseract_check == expected, "a missing Tesseract was not reported"


def test_reports_missing_tesseract_language() -> None:
    status = NativeToolsStatus(
        "/usr/bin/tesseract", ("eng", "deu"), DjvuTools("/usr/bin/djvused", None)
    )

    tesseract_check = native_checks(status)[0]

    missing_language = "rus"
    expected = ("FAIL", True)
    actual = (tesseract_check.status, missing_language in tesseract_check.message)
    assert actual == expected, (
        f"missing Tesseract language was not reported: {tesseract_check}"
    )


def test_reports_missing_djvu_tool() -> None:
    status = NativeToolsStatus(
        "/usr/bin/tesseract", ("eng",), DjvuTools("/usr/bin/djvused", None)
    )

    djvu_check = native_checks(status)[1]

    missing_tool = "ddjvu"
    expected = ("FAIL", True)
    actual = (djvu_check.status, missing_tool in djvu_check.message)
    assert actual == expected, f"missing DjVuLibre tool was not reported: {djvu_check}"


def test_lists_no_install_commands_when_native_tools_pass() -> None:
    checks = (
        DiagnosticCheck("Tesseract", "OK", "Executable found."),
        DiagnosticCheck("DjVuLibre", "OK", "Executables found."),
        DiagnosticCheck("CUDA", "FAIL", "No devices."),
    )

    expected_empty: tuple[tuple[str, str], ...] = ()
    assert native_install_commands(checks) == expected_empty, (
        "install commands were listed without a failed native tool"
    )


def test_installs_only_djvulibre_when_tesseract_passes() -> None:
    checks = (
        DiagnosticCheck("Tesseract", "OK", "Executable found."),
        DiagnosticCheck("DjVuLibre", "FAIL", "Missing executables: djvused."),
    )

    expected = (
        ("Debian/Ubuntu", "sudo apt install djvulibre-bin"),
        ("Fedora/RHEL", "sudo dnf install djvulibre"),
        ("Arch Linux", "sudo pacman -S djvulibre"),
    )
    assert native_install_commands(checks) == expected, (
        "install commands did not name only the DjVuLibre packages"
    )
