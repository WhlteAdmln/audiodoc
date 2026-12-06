# Copyright (c) 2026 Nikolai Zelensky
"""Tests for collecting the installation diagnostics."""

import pytest

from audiodoc import doctor
from audiodoc.config import Settings
from audiodoc.core.diagnostics import DiagnosticCheck
from audiodoc.document_engine.diagnostics import NativeToolsStatus
from audiodoc.document_engine.extractors.djvu.tools import DjvuTools


def _patch_doctor_checks(
    monkeypatch: pytest.MonkeyPatch,
    native_tools: NativeToolsStatus,
) -> None:
    monkeypatch.setattr(doctor, "collect_system_checks", lambda _source: ())
    monkeypatch.setattr(doctor, "load_settings", lambda _source: Settings())
    monkeypatch.setattr(
        doctor,
        "check_whisper_model",
        lambda _model: DiagnosticCheck("Whisper model", "OK", "Available."),
    )
    monkeypatch.setattr(
        doctor,
        "check_cuda_device",
        lambda _model: DiagnosticCheck("CUDA", "OK", "Not required."),
    )
    monkeypatch.setattr(doctor, "check_native_tools", lambda: native_tools)


def test_collect_doctor_checks_reports_native_tool_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_doctor_checks(
        monkeypatch,
        NativeToolsStatus(
            "/usr/bin/tesseract",
            ("eng", "rus"),
            DjvuTools("/usr/bin/djvused", "/usr/bin/ddjvu"),
        ),
    )

    checks = doctor.collect_doctor_checks({})

    actual = [(check.name, check.status) for check in checks[:2]]
    expected = [("Tesseract", "OK"), ("DjVuLibre", "OK")]
    assert actual == expected, "native tool checks did not report success first"


def test_collect_doctor_checks_reports_engine_checks_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_doctor_checks(
        monkeypatch,
        NativeToolsStatus(None, (), DjvuTools(None, "/opt/djvu/ddjvu")),
    )

    checks = doctor.collect_doctor_checks({})

    actual = [check.name for check in checks]
    expected = ["Tesseract", "DjVuLibre", "Whisper model", "CUDA"]
    assert actual == expected, "doctor checks were not collected in the usual order"
