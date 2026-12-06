# Copyright (c) 2026 Nikolai Zelensky

"""Tests for the admission of protected requests."""

import asyncio
from typing import Annotated

import httpx2
import pytest
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.testclient import TestClient

from audiodoc.core.http.admission import admitted_router, require_key
from audiodoc.core.http.error_handlers import register_error_handlers
from audiodoc.core.work_queue import WorkQueue
from tests.support.core.asgi import (
    RecordingSend,
    ScriptedReceive,
    body_messages,
    http_scope,
)
from tests.support.core.work_queues import closed_queue, open_queue


def _app(key: str, uploads: WorkQueue) -> FastAPI:
    router = admitted_router(
        lambda _request: key,
        lambda _request: uploads,
    )

    @router.post("/upload")
    async def upload(file: Annotated[UploadFile, File()]) -> dict[str, int]:
        return {"size": len(await file.read())}

    app = FastAPI()
    register_error_handlers(app)
    app.include_router(router)
    return app


def _check(
    authorization: str | None, expected_keys: str = "expected-secret"
) -> int | None:
    dependency = require_key(lambda _request: expected_keys)
    request = Request({"type": "http"})
    try:
        asyncio.run(dependency(request, authorization))
    except HTTPException as error:
        return error.status_code
    return None


def _post(app: FastAPI, token: str | None, content: bytes) -> httpx2.Response:
    headers = {} if token is None else {"Authorization": f"Bearer {token}"}
    return TestClient(app).post(
        "/upload",
        files={"file": ("ledger.csv", content, "text/csv")},
        headers=headers,
    )


def test_rejects_a_missing_key_before_reading_the_body() -> None:
    app = _app("ledger-Key_71", open_queue())
    messages = body_messages(b"--b7\r\n", b"Content-Disposition: form-data")
    receive = ScriptedReceive(messages)
    scope = http_scope([(b"content-type", b"multipart/form-data; boundary=b7")])

    asyncio.run(app(scope, receive, RecordingSend()))

    expected_unread = body_messages(b"--b7\r\n", b"Content-Disposition: form-data")
    assert receive.messages == expected_unread, "the body was read before the key"


def test_rejects_a_wrong_key() -> None:
    app = _app("ledger-Key_71", open_queue())

    response = _post(app, "ledger-Key_7", b"north,12")

    expected_status = 401
    assert response.status_code == expected_status, "a wrong key was admitted"


def test_checks_the_key_before_taking_an_upload_slot() -> None:
    app = _app("tally~Key-08", closed_queue())

    response = _post(app, None, b"south,4")

    expected_status = 401
    assert response.status_code == expected_status, "busy hid the missing key"


def test_rejects_a_request_when_every_upload_slot_is_taken() -> None:
    app = _app("tally~Key-08", closed_queue())

    response = _post(app, "tally~Key-08", b"east,93")

    expected_status = 503
    assert response.status_code == expected_status, "a request passed a full limit"


def test_answers_busy_with_a_retry_hint() -> None:
    app = _app("audit=Key 2", closed_queue())

    response = _post(app, "audit=Key 2", b"west,0")

    expected_retry = "30"
    assert response.headers.get("Retry-After") == expected_retry, "no retry hint"


def test_passes_an_admitted_request_to_the_route() -> None:
    app = _app("audit=Key 2", open_queue())

    response = _post(app, "audit=Key 2", b"center,505")

    expected_body = {"size": 10}
    assert response.json() == expected_body, "the route did not get the upload"


def test_releases_the_upload_slot_after_a_request() -> None:
    app = _app("cargo.Key/5", open_queue())
    _post(app, "cargo.Key/5", b"dock,1")

    response = _post(app, "cargo.Key/5", b"dock,22")

    expected_status = 200
    assert response.status_code == expected_status, "the upload slot leaked"


def test_documents_the_authorization_header() -> None:
    app = _app("chart#Key9", open_queue())

    operation = app.openapi()["paths"]["/upload"]["post"]

    names = [parameter["name"] for parameter in operation["parameters"]]
    expected_names = ["authorization"]
    assert names == expected_names, "OpenAPI lost the authorization header"


@pytest.mark.parametrize(
    "authorization",
    [
        None,
        "",
        "Bearer",
        "Bearer ",
        "Bearer wrong-secret",
        "Basic expected-secret",
        "expected-secret",
        "Bearerexpected-secret",
        "Bearer expected-secre",
        "Bearer expected-secret-and-more",
        "Bearer EXPECTED-SECRET",
        "Bearer expected-secret\x00",
        "Bearer expected\N{HYPHEN}secret",
        "Bearer секрет",
        "Bearer expected-secret, other",
        "Bearer " + "x" * 100_000,
    ],
    ids=[
        "missing",
        "empty",
        "scheme-only",
        "empty-token",
        "wrong",
        "basic",
        "no-scheme",
        "no-space",
        "prefix",
        "suffix",
        "upper-case",
        "nul",
        "unicode-hyphen",
        "cyrillic",
        "list",
        "huge",
    ],
)
def test_rejects_missing_or_wrong_credentials(authorization: str | None) -> None:
    status = _check(authorization)

    expected_status = 401
    assert status == expected_status, "a bad credential was accepted"


def test_asks_for_bearer_credentials_on_rejection() -> None:
    dependency = require_key(lambda _request: "expected-secret")
    request = Request({"type": "http"})

    checking = dependency(request, "Bearer nope")

    with pytest.raises(HTTPException) as caught:
        asyncio.run(checking)

    expected_headers = {"WWW-Authenticate": "Bearer"}
    assert caught.value.headers == expected_headers, "no Bearer challenge was sent"


@pytest.mark.parametrize(
    "authorization",
    ["Bearer expected-secret", "bearer expected-secret", "BEARER  expected-secret "],
)
def test_accepts_the_key_with_any_scheme_case(authorization: str) -> None:
    status = _check(authorization)

    assert status is None, "a valid credential was rejected"


@pytest.mark.parametrize("token", ["new-secret", "old-secret"])
def test_accepts_every_rotation_key(token: str) -> None:
    status = _check(f"Bearer {token}", " new-secret , old-secret ,")

    assert status is None, "a rotation key was rejected"


def test_skips_the_check_when_no_key_is_configured() -> None:
    status = _check(None, "")

    assert status is None, "an unconfigured key blocked the request"
