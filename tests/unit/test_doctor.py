# Copyright (c) 2026 Nikolai Zelensky
"""Tests for collecting the installation diagnostics."""

import pytest

from audiodoc import doctor
from audiodoc.config import Settings, load_settings
from audiodoc.core.diagnostics import DiagnosticCheck
from audiodoc.document_engine.diagnostics import NativeToolsStatus
from audiodoc.document_engine.extractors.djvu.tools import DjvuTools


def _patch_doctor_checks(
    monkeypatch: pytest.MonkeyPatch,
    native_tools: NativeToolsStatus,
) -> None:
    monkeypatch.setattr(doctor, "collect_system_checks", lambda _source, _keys: ())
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


def test_collect_doctor_checks_skips_native_tools_when_documents_are_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_doctor_checks(
        monkeypatch, NativeToolsStatus(None, (), DjvuTools(None, None))
    )

    checks = doctor.collect_doctor_checks({"AUDIODOC_ENGINES": "transcription"})

    expected = ["Whisper model", "CUDA"]
    assert [check.name for check in checks] == expected, "disabled tools were checked"


def test_collect_doctor_checks_skips_whisper_when_transcription_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_doctor_checks(
        monkeypatch,
        NativeToolsStatus("/usr/local/bin/tesseract", ("ukr",), DjvuTools(None, None)),
    )

    checks = doctor.collect_doctor_checks({"AUDIODOC_ENGINES": "document"})

    expected = ["Tesseract", "DjVuLibre"]
    assert [check.name for check in checks] == expected, "a disabled model was checked"


def test_collect_doctor_checks_passes_the_keys_of_the_enabled_engines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_doctor_checks(
        monkeypatch, NativeToolsStatus(None, (), DjvuTools(None, None))
    )
    received: list[tuple[str, ...]] = []
    monkeypatch.setattr(
        doctor,
        "collect_system_checks",
        lambda _source, keys: received.append(tuple(keys)) or (),
    )

    doctor.collect_doctor_checks({"AUDIODOC_ENGINES": "document"})

    expected = [("AUDIODOC_DOCUMENT_KEY",)]
    assert received == expected, "the system checks got the keys of disabled engines"


def test_collect_doctor_checks_reports_invalid_settings_as_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_doctor_checks(
        monkeypatch, NativeToolsStatus(None, (), DjvuTools(None, None))
    )
    monkeypatch.setattr(doctor, "load_settings", load_settings)

    checks = doctor.collect_doctor_checks({"AUDIODOC_ENGINES": "video"})

    actual = [(check.name, check.status) for check in checks]
    expected = [
        ("Tesseract", "FAIL"),
        ("DjVuLibre", "FAIL"),
        ("Configuration", "FAIL"),
    ]
    assert actual == expected, "invalid engines did not fall back and fail"
