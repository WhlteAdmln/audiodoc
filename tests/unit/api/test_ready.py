# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the readiness endpoint."""

import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from audiodoc.api import ready as ready_module
from audiodoc.config import Settings
from audiodoc.document_engine import diagnostics as diagnostics_module
from audiodoc.document_engine import native_tools as native_tools_module
from audiodoc.document_engine.engine import DocumentEngine
from audiodoc.document_engine.extractors.djvu.tools import DjvuTools
from audiodoc.document_engine.native_tools import NativeToolsProbe
from audiodoc.transcription_engine.engine import TranscriptionEngine
from audiodoc.transcription_engine.model import ModelHolder
from tests.support.api_app import app_with_router
from tests.support.document_engine.native_tools import (
    FakeNativeToolsCheck,
    no_native_tools,
)
from tests.support.document_engine.tesseract import FakeTesseract
from tests.support.transcription_engine.whisper import failed_model_holder


@pytest.fixture(name="tesseract")
def fixture_tesseract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeTesseract:
    """Put a fake Tesseract alone on PATH."""
    fake = FakeTesseract(tmp_path)
    monkeypatch.setenv("PATH", str(fake.bin_dir))
    return fake


def _set_native_tool_lookup(
    monkeypatch: pytest.MonkeyPatch,
    missing: str | None = None,
) -> None:
    """Control native executable discovery in diagnostics tests."""
    monkeypatch.setattr(
        diagnostics_module.shutil,
        "which",
        lambda name: None if name == missing else f"/usr/bin/{name}",
    )


def test_check_native_tools_handles_a_failing_language_list(
    tesseract: FakeTesseract, monkeypatch: pytest.MonkeyPatch
) -> None:
    tesseract.configure(languages_exit_code=3)
    _set_native_tool_lookup(monkeypatch)

    status = diagnostics_module.check_native_tools()

    expected = ("/usr/bin/tesseract", (), True)
    assert (status.tesseract, status.languages, status.djvulibre) == expected, (
        "a failing language list must leave the tools and no languages"
    )


def test_check_native_tools_handles_a_tesseract_that_cannot_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty_bin = tmp_path / "no-programs"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))
    _set_native_tool_lookup(monkeypatch)

    status = diagnostics_module.check_native_tools()

    expected = ("/usr/bin/tesseract", (), True)
    assert (status.tesseract, status.languages, status.djvulibre) == expected, (
        "a Tesseract that cannot start must leave the tools and no languages"
    )


def test_check_native_tools_reports_available_tools(
    tesseract: FakeTesseract, monkeypatch: pytest.MonkeyPatch
) -> None:
    tesseract.configure(languages=["rus", "eng", "eng"])
    _set_native_tool_lookup(monkeypatch)

    status = diagnostics_module.check_native_tools()

    expected = (
        "/usr/bin/tesseract",
        ("eng", "rus"),
        DjvuTools("/usr/bin/djvused", "/usr/bin/ddjvu"),
        True,
    )
    actual = (
        status.tesseract,
        status.languages,
        status.djvu_tools,
        status.djvulibre,
    )
    assert actual == expected, "available tools or sorted languages are wrong"


def test_check_native_tools_handles_missing_pytesseract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "pytesseract", None)
    _set_native_tool_lookup(monkeypatch)

    status = diagnostics_module.check_native_tools()

    expected = ("/usr/bin/tesseract", (), True)
    assert (status.tesseract, status.languages, status.djvulibre) == expected, (
        "a missing pytesseract must leave the tools and no languages"
    )


def test_check_native_tools_propagates_a_language_list_that_is_not_utf8(
    tesseract: FakeTesseract, monkeypatch: pytest.MonkeyPatch
) -> None:
    tesseract.print_language_listing(b"spa\n\xfe\xffita\n")
    _set_native_tool_lookup(monkeypatch)

    with pytest.raises(UnicodeDecodeError) as caught:
        diagnostics_module.check_native_tools()

    assert caught.type is UnicodeDecodeError, "the decoding error was wrapped"


def test_check_native_tools_reports_missing_tesseract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "pytesseract", None)
    _set_native_tool_lookup(monkeypatch, missing="tesseract")

    status = diagnostics_module.check_native_tools()

    expected = (None, (), True)
    assert (status.tesseract, status.languages, status.djvulibre) == expected, (
        "a missing tesseract must be reported without languages"
    )


@pytest.mark.usefixtures("tesseract")
@pytest.mark.parametrize("missing_tool", ["djvused", "ddjvu"])
def test_check_native_tools_reports_each_missing_djvu_tool(
    monkeypatch: pytest.MonkeyPatch,
    missing_tool: str,
) -> None:
    _set_native_tool_lookup(monkeypatch, missing=missing_tool)

    status = diagnostics_module.check_native_tools()

    expected = ("/usr/bin/tesseract", False, None)
    actual = (
        status.tesseract,
        status.djvulibre,
        getattr(status.djvu_tools, missing_tool),
    )
    assert actual == expected, f"missing {missing_tool} is not reported"


@pytest.mark.usefixtures("tesseract")
def test_check_native_tools_reports_djvulibre_without_djvutxt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _set_native_tool_lookup(monkeypatch, missing="djvutxt")

    status = diagnostics_module.check_native_tools()

    assert status.djvulibre is True, "djvulibre was not reported without djvutxt"


def _create_ready_app() -> object:
    app = FastAPI()
    app.state.settings = Settings(AUDIODOC_DOCUMENT_KEY="document-ready-test-key")
    app.state.transcription_engine = TranscriptionEngine(
        app.state.settings.transcription()
    )
    app.state.document_engine = DocumentEngine(app.state.settings.document())
    app.include_router(ready_module.router)
    return app


def test_ready_is_public_and_reports_native_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        native_tools_module,
        "check_native_tools",
        lambda: diagnostics_module.NativeToolsStatus(
            "/usr/bin/tesseract",
            ("eng", "rus"),
            DjvuTools("/usr/bin/djvused", "/usr/bin/ddjvu"),
        ),
    )
    application = _create_ready_app()
    monkeypatch.setattr(
        application.state.transcription_engine.model_holder, "_model", object()
    )
    client = TestClient(application)

    response = client.get("/ready")

    expected = (
        200,
        {
            "tesseract": True,
            "languages": ["eng", "rus"],
            "djvulibre": True,
            "model_loaded": True,
        },
    )
    assert (response.status_code, response.json()) == expected, (
        "an unauthenticated readiness request did not report the dependencies"
    )


def test_ready_reports_missing_programs_without_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        native_tools_module,
        "check_native_tools",
        lambda: diagnostics_module.NativeToolsStatus(
            None,
            (),
            DjvuTools("/usr/bin/djvused", None),
        ),
    )
    application = _create_ready_app()
    monkeypatch.setattr(
        application.state.transcription_engine.model_holder, "_model", None
    )

    response = TestClient(application).get(
        "/ready",
        headers={"Authorization": "Bearer document-ready-test-key"},
    )

    expected = (
        200,
        {
            "tesseract": False,
            "languages": [],
            "djvulibre": False,
            "model_loaded": False,
        },
    )
    assert (response.status_code, response.json()) == expected, (
        "missing programs were not reported as unavailable"
    )


def test_ready_reports_unloaded_model_after_model_load_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(native_tools_module, "check_native_tools", no_native_tools)
    client = TestClient(
        app_with_router(ready_module.router, model_holder=failed_model_holder())
    )

    response = client.get("/ready")

    assert response.json()["model_loaded"] is False, "a failed model looks loaded"


def test_ready_answers_service_unavailable_when_the_check_is_late(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("nld",), held=True)
    monkeypatch.setattr(native_tools_module, "check_native_tools", check)
    application = app_with_router(
        ready_module.router, model_holder=ModelHolder(Settings().transcription())
    )
    application.state.document_engine.probe = NativeToolsProbe(timeout=0.02)

    response = TestClient(application).get("/ready")
    check.release.set()

    actual = (
        response.status_code,
        response.json()["code"],
        response.headers.get("Retry-After"),
    )
    expected = (503, "diagnostics_timeout", "30")
    assert actual == expected, "a late native tool check did not answer 503"


def test_ready_omits_the_model_when_transcription_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        native_tools_module,
        "check_native_tools",
        lambda: diagnostics_module.NativeToolsStatus(
            "/opt/bin/tesseract",
            ("deu",),
            DjvuTools("/opt/bin/djvused", "/opt/bin/ddjvu"),
        ),
    )
    application = app_with_router(ready_module.router)
    application.state.transcription_engine = None

    response = TestClient(application).get("/ready")

    expected = {"tesseract": True, "languages": ["deu"], "djvulibre": True}
    assert response.json() == expected, "ready reported a disabled model"


def test_ready_omits_the_native_tools_when_documents_are_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(native_tools_module, "check_native_tools", no_native_tools)
    application = app_with_router(ready_module.router)
    application.state.document_engine = None

    response = TestClient(application).get("/ready")

    expected = {"model_loaded": False}
    assert response.json() == expected, "ready reported disabled document tools"


def test_ready_skips_the_native_tool_check_when_documents_are_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check = FakeNativeToolsCheck(("fra",))
    monkeypatch.setattr(native_tools_module, "check_native_tools", check)
    application = app_with_router(ready_module.router)
    application.state.document_engine = None

    response = TestClient(application).get("/ready")

    observed = (response.status_code, check.calls)
    expected = (200, 0)
    assert observed == expected, "the native tools of a disabled engine were checked"
