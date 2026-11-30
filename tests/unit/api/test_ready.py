# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the readiness endpoint."""

import sys
from collections.abc import Callable
from types import ModuleType

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from audiodoc.api import native_tools as native_tools_module
from audiodoc.api import ready as ready_module
from audiodoc.api.native_tools import NativeToolsProbe
from audiodoc.config import Settings
from audiodoc.document_engine import diagnostics as diagnostics_module
from audiodoc.document_engine.extractors.djvu.tools import DjvuTools
from audiodoc.transcription.model import ModelHolder
from tests.support.api_app import app_with_router
from tests.support.native_tools import FakeNativeToolsCheck
from tests.support.whisper import failed_model_holder, no_native_tools


class _FakeTesseractError(RuntimeError):
    pass


class _UnexpectedTesseractError(Exception):
    pass


def _install_fake_pytesseract(
    monkeypatch: pytest.MonkeyPatch,
    get_languages: Callable[..., list[str]],
) -> None:
    module = ModuleType("pytesseract")
    module.__dict__.update(
        {
            "TesseractError": _FakeTesseractError,
            "get_languages": get_languages,
        }
    )
    monkeypatch.setitem(sys.modules, "pytesseract", module)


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


@pytest.mark.parametrize("error_type", [OSError, _FakeTesseractError])
def test_check_native_tools_handles_tesseract_language_errors(
    monkeypatch: pytest.MonkeyPatch,
    error_type: type[Exception],
) -> None:
    def fail_get_languages(**_kwargs: object) -> list[str]:
        raise error_type()

    _install_fake_pytesseract(monkeypatch, fail_get_languages)
    _set_native_tool_lookup(monkeypatch)

    status = diagnostics_module.check_native_tools()

    expected = ("/usr/bin/tesseract", (), True)
    assert (status.tesseract, status.languages, status.djvulibre) == expected, (
        "a Tesseract language error must leave the tools and no languages"
    )


def test_check_native_tools_reports_available_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_pytesseract(
        monkeypatch,
        lambda **_kwargs: ["rus", "eng", "eng"],
    )
    _set_native_tool_lookup(monkeypatch)

    status = diagnostics_module.check_native_tools()

    expected = (
        "/usr/bin/tesseract",
        ("eng", "rus"),
        DjvuTools("/usr/bin/djvutxt", "/usr/bin/djvused", "/usr/bin/ddjvu"),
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


def test_check_native_tools_propagates_unexpected_tesseract_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_get_languages(**_kwargs: object) -> list[str]:
        raise _UnexpectedTesseractError

    _install_fake_pytesseract(monkeypatch, fail_get_languages)
    _set_native_tool_lookup(monkeypatch)

    with pytest.raises(_UnexpectedTesseractError) as caught:
        diagnostics_module.check_native_tools()

    assert caught.type is _UnexpectedTesseractError, "the error was wrapped"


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


@pytest.mark.parametrize("missing_tool", ["djvutxt", "djvused", "ddjvu"])
def test_check_native_tools_reports_each_missing_djvu_tool(
    monkeypatch: pytest.MonkeyPatch,
    missing_tool: str,
) -> None:
    _install_fake_pytesseract(monkeypatch, lambda **_kwargs: ["eng", "rus"])
    _set_native_tool_lookup(monkeypatch, missing=missing_tool)

    status = diagnostics_module.check_native_tools()

    expected = ("/usr/bin/tesseract", False, None)
    actual = (
        status.tesseract,
        status.djvulibre,
        getattr(status.djvu_tools, missing_tool),
    )
    assert actual == expected, f"missing {missing_tool} is not reported"


def _create_ready_app() -> object:
    app = FastAPI()
    app.state.settings = Settings(AUDIODOC_DOCUMENT_KEY="document-ready-test-key")
    app.state.model_holder = ModelHolder()
    app.state.native_tools_probe = NativeToolsProbe()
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
            DjvuTools("/usr/bin/djvutxt", "/usr/bin/djvused", "/usr/bin/ddjvu"),
        ),
    )
    application = _create_ready_app()
    monkeypatch.setattr(application.state.model_holder, "_model", object())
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
            DjvuTools(None, "/usr/bin/djvused", None),
        ),
    )
    application = _create_ready_app()
    monkeypatch.setattr(application.state.model_holder, "_model", None)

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
    application = app_with_router(ready_module.router, model_holder=ModelHolder())
    application.state.native_tools_probe = NativeToolsProbe(timeout=0.02)

    response = TestClient(application).get("/ready")
    check.release.set()

    actual = (
        response.status_code,
        response.json()["code"],
        response.headers.get("Retry-After"),
    )
    expected = (503, "diagnostics_timeout", "30")
    assert actual == expected, "a late native tool check did not answer 503"
