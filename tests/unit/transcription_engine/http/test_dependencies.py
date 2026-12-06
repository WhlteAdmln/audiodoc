# Copyright (c) 2026 Nikolai Zelensky
"""Tests for the dependencies of the transcription engine routes."""

from fastapi.testclient import TestClient

from audiodoc.transcription_engine.http.router import router
from tests.support.transcription_engine.api_app import app_with_router


def test_answers_a_disabled_engine_with_engine_disabled() -> None:
    application = app_with_router(router)
    application.state.transcription_engine = None
    upload = ("interview.ogg", b"OggS-fake-voice", "audio/ogg")

    response = TestClient(application).post("/transcribe", files={"file": upload})

    actual = (
        response.status_code,
        response.json(),
        response.headers.get("Retry-After"),
    )
    expected = (
        503,
        {"detail": "Эта функция отключена на сервере", "code": "engine_disabled"},
        None,
    )
    assert actual == expected, "a disabled transcription engine did not answer 503"


def test_answers_a_disabled_engine_before_reading_the_body() -> None:
    application = app_with_router(router)
    application.state.transcription_engine = None
    body = b"--edge\r\nthis is not a multipart part"

    response = TestClient(application).post(
        "/transcribe",
        content=body,
        headers={"Content-Type": "multipart/form-data; boundary=edge"},
    )

    expected = (503, "engine_disabled")
    assert (response.status_code, response.json()["code"]) == expected, (
        "the body of a request to a disabled engine was read"
    )
