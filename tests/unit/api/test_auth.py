# Copyright (c) 2026 Nikolai Zelensky

"""Tests for API key authentication."""

import re

import pytest
from fastapi.testclient import TestClient

from audiodoc.api.auth import check_security_settings
from audiodoc.config import Settings
from audiodoc.main import create_app

AUDIO_KEY = "audio-K3y_~-2026"
DOCUMENT_KEY = "doc-9f!Q-key=="
NOTE = {"file": ("note.txt", b"short test", "text/plain")}
VOICE = {"file": ("voice.ogg", b"fake audio", "audio/ogg")}


def _security_error(
    audio: str,
    document: str,
    *,
    allow: bool = False,
    engines: tuple[str, ...] = ("transcription", "document"),
) -> str:
    configured = Settings(
        AUDIODOC_AUDIO_KEY=audio,
        AUDIODOC_DOCUMENT_KEY=document,
        ALLOW_UNAUTHENTICATED=allow,
        AUDIODOC_ENGINES=engines,
    )
    try:
        check_security_settings(configured)
    except RuntimeError as error:
        return str(error)
    return ""


@pytest.fixture(name="client")
def fixture_client() -> TestClient:
    """Create a client for an application with separate audio and document keys."""
    return TestClient(
        create_app(
            Settings(AUDIODOC_DOCUMENT_KEY=DOCUMENT_KEY, AUDIODOC_AUDIO_KEY=AUDIO_KEY)
        )
    )


@pytest.mark.parametrize(
    ("audio", "document", "missing"),
    [
        ("", "document-secret", "AUDIODOC_AUDIO_KEY"),
        ("audio-secret", "   ", "AUDIODOC_DOCUMENT_KEY"),
        (", ,", "document-secret", "AUDIODOC_AUDIO_KEY"),
        ("", ",", "AUDIODOC_AUDIO_KEY, AUDIODOC_DOCUMENT_KEY"),
    ],
    ids=["audio-empty", "document-blank", "commas-only", "both"],
)
def test_fails_closed_when_keys_are_missing(
    audio: str, document: str, missing: str
) -> None:
    message = _security_error(audio, document)

    assert message.startswith(f"Missing API keys: {missing}."), "missing keys passed"


@pytest.mark.parametrize(
    ("engines", "audio", "document"),
    [
        (("document",), "", "document-only-K7q-long"),
        (("transcription",), "audio-only-Z3p-long-key", ""),
        (("document",), "shared-Rk2-long-key", "shared-Rk2-long-key"),
        (("document",), "ключ", "document-only-Pf5-long"),
    ],
    ids=["no-audio-key", "no-document-key", "shared", "invalid-disabled-key"],
)
def test_checks_only_the_keys_of_the_enabled_engines(
    engines: tuple[str, ...], audio: str, document: str
) -> None:
    message = _security_error(audio, document, engines=engines)

    expected_message = ""
    assert message == expected_message, "the key of a disabled engine was checked"


def test_reports_the_missing_key_of_the_only_enabled_engine() -> None:
    message = _security_error("", "", engines=("transcription",))

    expected = "Missing API keys: AUDIODOC_AUDIO_KEY."
    assert message.startswith(expected), "the key of a disabled engine was required"


def test_allows_missing_keys_only_when_explicitly_enabled() -> None:
    message = _security_error("", "", allow=True)

    expected_message = ""
    assert message == expected_message, "the explicit opt-out was ignored"


@pytest.mark.parametrize(
    ("audio", "document", "allow"),
    [
        ("shared-secret", "shared-secret", False),
        ("new-secret, shared-secret", "shared-secret, old-secret", False),
        ("  padded-secret ", "padded-secret", False),
        ("shared-secret", "shared-secret", True),
    ],
    ids=["same", "rotation-overlap", "whitespace", "opt-out"],
)
def test_fails_closed_when_apis_share_a_key(
    audio: str, document: str, *, allow: bool
) -> None:
    message = _security_error(audio, document, allow=allow)

    expected_message = (
        "AUDIODOC_AUDIO_KEY and AUDIODOC_DOCUMENT_KEY must not share any key values."
    )
    assert message == expected_message, "a shared key was accepted"


@pytest.mark.parametrize(
    ("audio", "document", "names"),
    [
        ("ключ-42", "document-7Hq", "AUDIODOC_AUDIO_KEY"),
        ("audio-x9Z", "old-ascii-1, café-new", "AUDIODOC_DOCUMENT_KEY"),
        ("Schlüssel", "鍵-2026", "AUDIODOC_AUDIO_KEY, AUDIODOC_DOCUMENT_KEY"),
    ],
    ids=["audio", "document-rotation", "both"],
)
def test_rejects_keys_with_non_ascii_characters(
    audio: str, document: str, names: str
) -> None:
    message = _security_error(audio, document)

    expected_message = (
        f"API keys must contain only ASCII characters: {names}. "
        "Replace them with keys made of ASCII characters only."
    )
    assert message == expected_message, "a non-ASCII key passed startup"


@pytest.mark.parametrize(
    ("audio", "document", "names"),
    [
        ("audio-7Kq2", "document-Wq4-long-1", "AUDIODOC_AUDIO_KEY"),
        ("audio-Rt5-long-key", "old-doc-Lm8-long, new-9", "AUDIODOC_DOCUMENT_KEY"),
        ("a1", "fifteen-chars-1", "AUDIODOC_AUDIO_KEY, AUDIODOC_DOCUMENT_KEY"),
    ],
    ids=["audio", "document-rotation", "both"],
)
def test_rejects_keys_shorter_than_sixteen_characters(
    audio: str, document: str, names: str
) -> None:
    message = _security_error(audio, document)

    expected_message = (
        f"API keys must be at least 16 characters long: {names}. "
        "Replace them with longer random keys."
    )
    assert message == expected_message, "a short key passed startup"


def test_accepts_a_key_of_exactly_sixteen_characters() -> None:
    message = _security_error("audio-16-chars-X", "document-Zp3-key-long")

    expected_message = ""
    assert message == expected_message, "a sixteen-character key was rejected"


def test_does_not_reveal_non_ascii_keys_in_the_error() -> None:
    message = _security_error("pässword-81", "document-Wq4")

    assert re.search("pässword-81", message) is None, "a key leaked into the error"


def test_does_not_reveal_keys_in_the_error() -> None:
    message = _security_error("", "shared-ab12, shared-ab12")

    assert re.search("shared-ab12", message) is None, "a key leaked into the error"


@pytest.mark.parametrize(
    ("path", "files", "token"),
    [
        ("/process-document", NOTE, None),
        ("/process-document", NOTE, "wrong"),
        ("/process-document", NOTE, AUDIO_KEY),
        ("/transcribe", VOICE, None),
        ("/transcribe", VOICE, DOCUMENT_KEY),
        ("/transcribe", VOICE, f"{AUDIO_KEY},{DOCUMENT_KEY}"),
    ],
    ids=[
        "document-missing",
        "document-wrong",
        "document-with-audio-key",
        "audio-missing",
        "audio-with-document-key",
        "audio-key-list",
    ],
)
def test_route_rejects_a_key_of_another_api(
    client: TestClient,
    path: str,
    files: dict[str, tuple[str, bytes, str]],
    token: str | None,
) -> None:
    headers = {} if token is None else {"Authorization": f"Bearer {token}"}

    response = client.post(path, files=files, headers=headers)

    expected_status = 401
    assert response.status_code == expected_status, "a foreign key was accepted"


@pytest.mark.parametrize(
    ("path", "files"),
    [("/transcribe", VOICE), ("/process-document", NOTE)],
    ids=["audio", "document"],
)
def test_route_reports_rejected_key_with_code(
    client: TestClient,
    path: str,
    files: dict[str, tuple[str, bytes, str]],
) -> None:
    response = client.post(
        path, files=files, headers={"Authorization": "Bearer stale-7Hq"}
    )

    expected_body = {"detail": "Unauthorized", "code": "unauthorized"}
    assert response.json() == expected_body, "the rejection gave no error code"


def test_document_route_accepts_its_own_key(client: TestClient) -> None:
    response = client.post(
        "/process-document",
        files=NOTE,
        headers={"Authorization": f"Bearer {DOCUMENT_KEY}"},
    )

    expected_status = 200
    assert response.status_code == expected_status, "the document key was rejected"


@pytest.mark.parametrize(
    ("index", "path", "token", "files"),
    [
        (0, "/process-document", "document-two", NOTE),
        (1, "/process-document", "document-one", NOTE),
        (0, "/transcribe", "whisper-two", VOICE),
        (1, "/transcribe", "whisper-one", VOICE),
    ],
)
def test_keys_are_scoped_to_their_own_application(
    index: int, path: str, token: str, files: dict[str, tuple[str, bytes, str]]
) -> None:
    applications = [
        create_app(
            Settings(
                AUDIODOC_DOCUMENT_KEY="document-one", AUDIODOC_AUDIO_KEY="whisper-one"
            )
        ),
        create_app(
            Settings(
                AUDIODOC_DOCUMENT_KEY="document-two", AUDIODOC_AUDIO_KEY="whisper-two"
            )
        ),
    ]

    response = TestClient(applications[index]).post(
        path, files=files, headers={"Authorization": f"Bearer {token}"}
    )

    expected_status = 401
    assert response.status_code == expected_status, "a key crossed applications"
