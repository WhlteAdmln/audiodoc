# Copyright (c) 2026 Nikolai Zelensky

"""Tests for api error handlers."""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from importlib import import_module
from types import SimpleNamespace
from typing import Never

import pytest
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from audiodoc.api.error_handlers import register_error_handlers
from audiodoc.api.request_id import RequestIdFilter, RequestIdMiddleware
from audiodoc.config import Settings
from audiodoc.core.errors import AppError, PayloadTooLargeError, ServerBusyError
from audiodoc.core.work_queue import WorkQueue
from audiodoc.document_engine.errors.documents import (
    DependencyMissingError,
    DocumentRejectedError,
    ProcessingTimeoutError,
    UnsupportedFormatError,
)
from audiodoc.transcription_engine.errors import (
    AudioTooLongError,
    InvalidAudioError,
    ModelNotReadyError,
    TranscriptionTimeoutError,
)


class _UnexpectedServerError(RuntimeError):
    """Raised to exercise the sanitized unexpected-error handler."""

    def __init__(self) -> None:
        """Initialize the test exception with its private detail."""
        super().__init__("private /srv/audiodoc/secret.txt")


def _document_result() -> object:
    return {
        "format": "txt",
        "text": "plain text",
        "characters": 10,
        "truncated": False,
    }


@pytest.mark.parametrize(
    ("error_type", "status_code", "code", "detail", "headers"),
    [
        (AppError, 500, "internal_error", "Внутренняя ошибка сервиса", {}),
        (
            ServerBusyError,
            503,
            "server_busy",
            "Сервис занят. Повторите запрос позже",
            {"Retry-After": "30"},
        ),
        (
            DocumentRejectedError,
            400,
            "document_rejected",
            "Документ не может быть обработан",
            {},
        ),
        (
            UnsupportedFormatError,
            400,
            "unsupported_format",
            "Формат не поддерживается Document Engine",
            {},
        ),
        (PayloadTooLargeError, 413, "payload_too_large", "Файл слишком большой", {}),
        (
            ProcessingTimeoutError,
            504,
            "processing_timeout",
            "Превышено время обработки",
            {},
        ),
        (
            DependencyMissingError,
            503,
            "dependency_missing",
            "\u041d\u0430 сервере не установлена нужная программа",
            {},
        ),
        (
            InvalidAudioError,
            400,
            "invalid_audio",
            "\u041d\u0435 удалось прочитать аудиофайл",
            {},
        ),
        (AudioTooLongError, 400, "audio_too_long", "Аудио слишком длинное", {}),
        (
            ModelNotReadyError,
            503,
            "model_not_ready",
            "Модель Whisper ещё не загружена",
            {},
        ),
        (
            TranscriptionTimeoutError,
            504,
            "transcription_timeout",
            "Превышено время обработки аудио",
            {},
        ),
    ],
)
def test_typed_errors_return_status_code_detail_and_headers(
    error_type: type[AppError],
    status_code: int,
    code: str,
    detail: str,
    headers: dict[str, str],
) -> None:
    app = FastAPI()
    register_error_handlers(app)
    router = APIRouter()

    @router.get("/error")
    async def raise_typed_error() -> None:
        raise error_type()

    app.include_router(router)
    response = TestClient(app).get("/error")

    actual = (
        response.status_code,
        response.json(),
        response.headers.get("retry-after"),
    )
    expected = (
        status_code,
        {"detail": detail, "code": code},
        headers.get("Retry-After"),
    )
    assert actual == expected, "the typed error was mapped to the wrong response"


def _http_error_response(status_code: int, detail: str) -> SimpleNamespace:
    app = FastAPI()
    register_error_handlers(app)
    router = APIRouter()

    @router.get("/guarded")
    async def raise_http_error() -> None:
        raise HTTPException(
            status_code=status_code,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )

    app.include_router(router)
    return TestClient(app).get("/guarded")


def test_unauthorized_error_returns_detail_and_code() -> None:
    detail = "Unauthorized"

    response = _http_error_response(401, detail)

    expected = (401, {"detail": detail, "code": "unauthorized"})
    actual = (response.status_code, response.json())
    assert actual == expected, "the authentication failure has no machine-readable code"


def test_unauthorized_error_keeps_its_challenge_header() -> None:
    response = _http_error_response(401, "Bad bearer token")

    expected_challenge = "Bearer"
    assert response.headers.get("www-authenticate") == expected_challenge, (
        "the authentication challenge was dropped"
    )


def test_unlisted_http_error_returns_generic_code() -> None:
    detail = "Teapot refuses coffee"

    response = _http_error_response(418, detail)

    expected = (418, {"detail": detail, "code": "http_error"})
    actual = (response.status_code, response.json())
    assert actual == expected, "an unlisted HTTP error has no generic code"


def test_raised_not_found_error_returns_not_found_code() -> None:
    detail = "Archive 7 is gone"

    response = _http_error_response(404, detail)

    expected = (404, {"detail": detail, "code": "not_found"})
    actual = (response.status_code, response.json())
    assert actual == expected, "a raised 404 error has no not_found code"


def test_bodyless_http_error_returns_empty_body() -> None:
    response = _http_error_response(304, "Cached copy is fresh")

    expected = (304, b"")
    actual = (response.status_code, response.content)
    assert actual == expected, "a status without a body got a body"


def test_unknown_path_returns_not_found_code() -> None:
    app = FastAPI()
    register_error_handlers(app)

    response = TestClient(app).get("/no-such-path/42")

    expected = (404, {"detail": "Not Found", "code": "not_found"})
    actual = (response.status_code, response.json())
    assert actual == expected, "an unknown path has no not_found code"


def test_wrong_method_returns_method_not_allowed_code() -> None:
    app = FastAPI()
    register_error_handlers(app)
    router = APIRouter()

    @router.post("/upload-slot")
    async def accept_upload() -> None:
        return None

    app.include_router(router)
    response = TestClient(app).get("/upload-slot")

    expected = (405, {"detail": "Method Not Allowed", "code": "method_not_allowed"})
    actual = (response.status_code, response.json())
    assert actual == expected, "a wrong method has no method_not_allowed code"


@pytest.mark.parametrize(
    "params",
    [{}, {"count": "seven"}, {"count": "1.5"}],
    ids=["missing", "word", "fraction"],
)
def test_validation_error_returns_detail_and_code(params: dict[str, str]) -> None:
    app = FastAPI()
    register_error_handlers(app)
    router = APIRouter()

    @router.get("/pages")
    async def read_pages(count: int) -> int:
        return count

    app.include_router(router)
    response = TestClient(app).get("/pages", params=params)

    expected = (422, {"detail": "Некорректный запрос", "code": "invalid_request"})
    actual = (response.status_code, response.json())
    assert actual == expected, "the validation error has no machine-readable code"


@pytest.fixture(name="unexpected_error_call")
def fixture_unexpected_error_call(caplog: pytest.LogCaptureFixture) -> SimpleNamespace:
    """Call a route that raises an unexpected exception; return response and log."""
    app = FastAPI()
    register_error_handlers(app)
    router = APIRouter()

    @router.get("/explode")
    async def explode() -> None:
        raise _UnexpectedServerError

    app.include_router(router)
    caplog.set_level(logging.ERROR)
    response = TestClient(app, raise_server_exceptions=False).get("/explode")
    return SimpleNamespace(response=response, log=caplog.text)


def test_unexpected_exception_returns_generic_message_without_details(
    unexpected_error_call: SimpleNamespace,
) -> None:
    response = unexpected_error_call.response
    actual = (response.status_code, response.json())
    expected = (500, {"detail": "Internal server error", "code": "internal_error"})
    assert actual == expected, "the unexpected error response is not generic"


def test_unexpected_exception_hides_private_file_name_from_response(
    unexpected_error_call: SimpleNamespace,
) -> None:
    private_file_name = "secret.txt"
    assert private_file_name not in unexpected_error_call.response.text, (
        "the response leaked a private file name"
    )


def test_unexpected_exception_logs_private_error_detail(
    unexpected_error_call: SimpleNamespace,
) -> None:
    private_error_detail = "private /srv/audiodoc/secret.txt"
    assert private_error_detail in unexpected_error_call.log, (
        "the error detail was not logged"
    )


def _exploding_app() -> FastAPI:
    app = FastAPI()
    register_error_handlers(app)
    app.add_middleware(RequestIdMiddleware)
    router = APIRouter()

    @router.get("/explode")
    async def explode() -> None:
        raise _UnexpectedServerError

    app.include_router(router)
    return app


def test_unexpected_exception_does_not_reach_the_server() -> None:
    response = TestClient(_exploding_app()).get("/explode")

    expected_status_code = 500
    assert response.status_code == expected_status_code, (
        "the unexpected error did not end with a 500 response"
    )


def test_unexpected_exception_is_logged_once_with_its_request_id(
    caplog: pytest.LogCaptureFixture,
) -> None:
    request_id = "crash-4711-ab"
    caplog.set_level(logging.ERROR)
    caplog.handler.addFilter(RequestIdFilter())

    TestClient(_exploding_app()).get("/explode", headers={"X-Request-ID": request_id})

    logged_request_ids = [record.request_id for record in caplog.records]
    expected = [request_id]
    assert logged_request_ids == expected, (
        "the unexpected error was not logged exactly once with its request ID"
    )


def test_unexpected_exception_after_response_start_keeps_the_response() -> None:
    app = FastAPI()
    register_error_handlers(app)
    router = APIRouter()

    async def chunks_then_failure() -> AsyncIterator[bytes]:
        yield b"first chunk of 93 bytes"
        raise _UnexpectedServerError

    @router.get("/stream")
    async def stream() -> StreamingResponse:
        return StreamingResponse(chunks_then_failure())

    app.include_router(router)
    response = TestClient(app).get("/stream")

    expected = (200, b"first chunk of 93 bytes")
    actual = (response.status_code, response.content)
    assert actual == expected, "the started response was replaced"


def _upload_document(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    process_document: Callable[..., Awaitable[object]],
    filename: str,
) -> SimpleNamespace:
    documents = import_module("audiodoc.api.documents")
    monkeypatch.setattr(documents, "process_document", process_document)
    app = FastAPI()
    app.state.settings = Settings(AUDIODOC_DOCUMENT_KEY="")
    app.state.document_queue = WorkQueue(1, 4, error_factory=ServerBusyError)
    app.state.document_uploads = WorkQueue(5, 0, error_factory=ServerBusyError)
    register_error_handlers(app)
    app.include_router(documents.router)
    response = TestClient(app).post(
        "/process-document",
        files={"file": (filename, b"plain text", "text/plain")},
    )
    return SimpleNamespace(response=response, log=caplog.text)


def _log_lines_starting_with(log: str, prefix: str) -> list[str]:
    return [line for line in log.splitlines() if line.startswith(prefix)]


@pytest.fixture(name="accepted_upload")
def fixture_accepted_upload(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> SimpleNamespace:
    """Upload a document whose name has a newline; return response and log."""

    async def fake_process_document(*_args: object, **_kwargs: object) -> object:
        return _document_result()

    caplog.set_level(logging.INFO)
    return _upload_document(
        caplog, monkeypatch, fake_process_document, "note\nINJECTED.log.txt"
    )


def test_document_with_newline_in_filename_is_accepted(
    accepted_upload: SimpleNamespace,
) -> None:
    expected_status_code = 200
    assert accepted_upload.response.status_code == expected_status_code, (
        "the document was not accepted"
    )


def test_document_filename_is_sanitized_before_logging(
    accepted_upload: SimpleNamespace,
) -> None:
    escaped_filename = "filename=note%0AINJECTED.log.txt"
    assert escaped_filename in accepted_upload.log, (
        "the file name was not escaped in the log"
    )


def test_document_filename_does_not_start_a_forged_log_line(
    accepted_upload: SimpleNamespace,
) -> None:
    forged_lines = _log_lines_starting_with(accepted_upload.log, "INJECTED.log.txt")
    expected_empty: list[str] = []
    assert forged_lines == expected_empty, "the file name forged a log line"


@pytest.fixture(name="rejected_upload")
def fixture_rejected_upload(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> SimpleNamespace:
    """Upload a rejected document whose name has a newline; return response, log."""

    async def reject_document(*_args: object, **_kwargs: object) -> Never:
        raise DocumentRejectedError

    caplog.set_level(logging.WARNING)
    return _upload_document(caplog, monkeypatch, reject_document, "bad\nFORGED.log.txt")


def test_typed_document_rejection_returns_rejection_response(
    rejected_upload: SimpleNamespace,
) -> None:
    response = rejected_upload.response
    actual = (response.status_code, response.json())
    expected = (
        400,
        {"detail": "Документ не может быть обработан", "code": "document_rejected"},
    )
    assert actual == expected, "the rejection was mapped to the wrong response"


def test_typed_document_rejection_is_logged(rejected_upload: SimpleNamespace) -> None:
    rejection_message = "Document rejected"
    assert rejection_message in rejected_upload.log, "the rejection was not logged"


def test_typed_document_rejection_is_logged_without_raw_filename(
    rejected_upload: SimpleNamespace,
) -> None:
    escaped_filename = "filename=bad%0AFORGED.log.txt"
    assert escaped_filename in rejected_upload.log, (
        "the file name was not escaped in the log"
    )


def test_typed_document_rejection_does_not_start_a_forged_log_line(
    rejected_upload: SimpleNamespace,
) -> None:
    forged_lines = _log_lines_starting_with(rejected_upload.log, "FORGED.log.txt")
    expected_empty: list[str] = []
    assert forged_lines == expected_empty, "the file name forged a log line"
