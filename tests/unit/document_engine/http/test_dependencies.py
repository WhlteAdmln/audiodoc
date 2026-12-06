# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the dependencies of the document engine routes."""

from fastapi.testclient import TestClient

from audiodoc.document_engine.http.router import router
from tests.support.document_engine.api_app import app_with_router


def test_answers_a_disabled_engine_with_engine_disabled() -> None:
    application = app_with_router(router)
    application.state.document_engine = None
    upload = ("minutes.txt", b"board meeting minutes", "text/plain")

    response = TestClient(application).post("/process-document", files={"file": upload})

    observed = (
        response.headers.get("Retry-After"),
        response.status_code,
        response.json(),
    )
    expected = (
        None,
        503,
        {"code": "engine_disabled", "detail": "Эта функция отключена на сервере"},
    )
    assert observed == expected, "a disabled document engine did not answer 503"


def test_answers_a_disabled_engine_before_reading_the_body() -> None:
    application = app_with_router(router)
    application.state.document_engine = None
    body = b"--fence\r\nbroken multipart"

    response = TestClient(application).post(
        "/process-document",
        content=body,
        headers={"Content-Type": "multipart/form-data; boundary=fence"},
    )

    expected = (503, "engine_disabled")
    assert (response.status_code, response.json()["code"]) == expected, (
        "the body of a request to a disabled engine was read"
    )
